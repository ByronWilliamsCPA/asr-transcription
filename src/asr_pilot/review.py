"""A blinded human-review page for the passages that changed between two transcription runs.

Input: the frozen diff of a key-term run against its baseline (`diff-vs-baseline.json`) and the two
`normalized.json` transcripts. Output: one self-contained HTML page (`review.html`) and a separate
machine-readable key (`review-key.json`) that records which of "Version A" and "Version B" is which run.

The page does not say which version is better and makes no accuracy claim. It collects a person's
judgment on each passage; `review-tally` merges those judgments with the key afterwards.

Blinding, honestly:

- The page carries only opaque per-passage ids, "Version A" and "Version B", and a group tag. The
  assignment of baseline and key-term run to A and B is a seeded, balanced choice (see `assign_versions`)
  and lives only in the key file. The seed is in the key file and is never put in the page or in the
  exported answers, because the seed plus this public code would rebuild the mapping.
- Nothing in an id, class, data attribute, title, comment or file name encodes the mapping. That is
  not proof against a determined reviewer: viewing the source next to the key file, or deriving the
  mapping from the seed, unblinds it. The folder that holds the page is named after the key-term run,
  and the group tag "contains a listed term" lets a reviewer who knows the key-term list guess which
  wording was boosted. The page limits accidental unblinding; it cannot prevent deliberate unblinding.
- Speaker labels are never shown: diarization labels swap between runs of the same audio.

Transcripts are untrusted data. Every transcript string goes through Jinja2 autoescaping, the script
never reads or writes transcript text, and a Content-Security-Policy meta tag allows no external
origin (`blob:` for the audio element only).
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from bisect import bisect_right
from dataclasses import asdict, dataclass
from pathlib import Path

from jinja2 import Environment

from .config import MEETING_TITLE
from .render import fmt_clock, section_starts
from .schema import JSON, Transcript

REVIEW_SEED = 20261220
GROUP_LISTED = "listed_term"
GROUP_OTHER = "other_change"
GROUP_TEXT = {GROUP_LISTED: "contains a listed term", GROUP_OTHER: "other change"}
RUN_BASELINE = "baseline"
RUN_BOOK = "book"
MAX_CONTEXT_WORDS = 60
SENTENCES_EACH_SIDE = 2  # counted as sentence ends: the one that closes the focal sentence, then the next
PAGE_FORMAT = "asr-review-page-v1"
ANSWERS_FORMAT = "asr-review-answers-v1"
KEY_FORMAT = "asr-review-key-v1"
VERDICTS = ("a", "b", "both_wrong", "both_ok", "cannot_tell")
SPOT_TERMS_NOTE = "16 of the 21 held-out spot terms were on the key-term list"

_TOKEN = re.compile(r"[a-z0-9]+")
_SENTENCE_END = re.compile(r"[.?!][\"')\]]*$")

KIND_PLAIN = "plain"
KIND_CHANGED = "chg"
KIND_OTHER = "oth"
KIND_GAP = "gap"


class ReviewError(ValueError):
    """The inputs cannot be turned into a trustworthy review page or tally."""


def tokens(word: str) -> list[str]:
    """Lowercase alphanumeric tokens of one word, the same split the diff file was computed on."""
    return _TOKEN.findall(word.lower())


@dataclass(frozen=True)
class Version:
    parts: tuple[tuple[str, str], ...]  # (kind, text) runs in reading order
    changed: str  # the changed words as text; "" when this version has no word at the marked point


@dataclass(frozen=True)
class Passage:
    id: str
    number: int
    seconds: float
    group: str
    agenda: str
    a: Version
    b: Version

    @property
    def clock(self) -> str:
        return fmt_clock(self.seconds)

    @property
    def iso(self) -> str:
        total = int(self.seconds)
        return f"PT{total // 3600}H{total % 3600 // 60}M{total % 60}S"


@dataclass(frozen=True)
class KeyEntry:
    id: str
    diff_id: int
    time: str
    group: str
    a: str  # RUN_BASELINE or RUN_BOOK
    b: str
    terms: tuple[str, ...]


class _Words:
    """A transcript as one flat word list, with the token-to-word map the diff ranges refer to."""

    def __init__(self, transcript: Transcript) -> None:
        self.words: list[str] = [w for seg in transcript.segments for w in seg.text.split()]
        self.token_word: list[int] = []
        for index, word in enumerate(self.words):
            self.token_word.extend([index] * len(tokens(word)))

    def words_for(self, token_range: tuple[int, int]) -> range:
        """Word indices holding the tokens in [start, end); empty when the range is empty."""
        start, end = token_range
        if not 0 <= start <= end <= len(self.token_word):
            raise ReviewError(f"token range {token_range} is outside the transcript ({len(self.token_word)} tokens)")
        if start == end:
            return range(0)
        return range(self.token_word[start], self.token_word[end - 1] + 1)

    def gap_position(self, token_index: int) -> int:
        """The word index before which an empty range at `token_index` sits."""
        if token_index >= len(self.token_word):
            return len(self.words)
        word = self.token_word[token_index]
        first_token_of_word = token_index == 0 or self.token_word[token_index - 1] != word
        return word if first_token_of_word else word + 1


def _ends_sentence(word: str) -> bool:
    return bool(_SENTENCE_END.search(word))


def _context_start(words: list[str], before: int) -> int:
    """First word of the context before index `before`: back to the start of the preceding sentence."""
    ends = 0
    i = before - 1
    while i >= 0:
        if _ends_sentence(words[i]):
            ends += 1
            if ends == SENTENCES_EACH_SIDE:
                return i + 1
        i -= 1
    return 0


def _context_end(words: list[str], after: int) -> int:
    """One past the last word of the context from index `after`: through the following sentence."""
    ends = 0
    i = after
    while i < len(words):
        if _ends_sentence(words[i]):
            ends += 1
            if ends == SENTENCES_EACH_SIDE:
                return i + 1
        i += 1
    return len(words)


def _runs(items: list[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    runs: list[tuple[str, str]] = []
    for kind, text in items:
        if runs and runs[-1][0] == kind and kind != KIND_GAP:
            runs[-1] = (kind, runs[-1][1] + " " + text)
        else:
            runs.append((kind, text))
    return tuple(runs)


def build_version(index: _Words, token_range: tuple[int, int], other_words: set[int]) -> Version:
    """One side of one passage: context words, the changed words marked, more context words."""
    focal = index.words_for(token_range)
    if focal:
        first, last_plus_one = focal.start, focal.stop
        # The last focal word itself can close a sentence, so the forward scan starts on it.
        after_from = focal.stop - 1
    else:
        first = last_plus_one = index.gap_position(token_range[0])
        after_from = first
    start, end = _context_start(index.words, first), _context_end(index.words, after_from)
    cut_before = start < first - MAX_CONTEXT_WORDS
    cut_after = end > last_plus_one + MAX_CONTEXT_WORDS
    start = max(start, first - MAX_CONTEXT_WORDS)
    end = min(end, last_plus_one + MAX_CONTEXT_WORDS)

    def kind_of(i: int) -> str:
        return KIND_OTHER if i in other_words else KIND_PLAIN

    items: list[tuple[str, str]] = []
    if cut_before:
        items.append((KIND_PLAIN, "\u2026"))
    items.extend((kind_of(i), index.words[i]) for i in range(start, first))
    if focal:
        items.extend((KIND_CHANGED, index.words[i]) for i in focal)
    else:
        items.append((KIND_GAP, ""))
    # Words after the focal span; a focal word that was also the forward-scan start is already placed.
    items.extend((kind_of(i), index.words[i]) for i in range(last_plus_one, end))
    if cut_after:
        items.append((KIND_PLAIN, "\u2026"))
    changed = " ".join(index.words[i] for i in focal)
    return Version(_runs(items), changed)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def opaque_id(seed: int, diff_id: int) -> str:
    return "r" + _digest(f"id:{seed}:{diff_id}")[:8]


def assign_versions(passages: list[JSON], seed: int) -> dict[int, tuple[str, str]]:
    """Which run is Version A for each passage: balanced within each group, ordered by a seeded hash.

    Inside a group the passages are sorted by sha256("order:<seed>:<id>") and the first run alternates
    along that order, so the split is exact (or off by one) and has no relation to the passage's time,
    kind or id. A hash is used instead of the random module so the result does not depend on the Python
    version. The starting run of each group is itself a hash of the seed.
    """
    out: dict[int, tuple[str, str]] = {}
    for group in (GROUP_LISTED, GROUP_OTHER):
        members = [p for p in passages if _group_of(p) == group]
        members.sort(key=lambda p: _digest(f"order:{seed}:{p['id']}"))
        flip = int(_digest(f"start:{seed}:{group}"), 16) & 1
        for rank, p in enumerate(members):
            baseline_first = (rank + flip) % 2 == 0
            out[p["id"]] = (RUN_BASELINE, RUN_BOOK) if baseline_first else (RUN_BOOK, RUN_BASELINE)
    return out


def _group_of(passage: JSON) -> str:
    return GROUP_LISTED if passage["involves_listed_term"] else GROUP_OTHER


def _check_text(version: Version, expected: str, passage_id: int, label: str) -> None:
    # A word with no letter or digit (for example "&") carries no token, so the diff file leaves it out.
    actual = " ".join(w for w in version.changed.split() if tokens(w))
    if actual != " ".join(w for w in expected.split() if tokens(w)):
        raise ReviewError(
            f"passage {passage_id}: the {label} words found by token range ({version.changed!r}) "
            f"do not match the diff file ({expected!r}); the files may not belong together"
        )


def _other_words(index: _Words, passages: list[JSON], range_key: str, skip: int) -> set[int]:
    found: set[int] = set()
    for q in passages:
        if q["id"] != skip:
            found.update(index.words_for(tuple(q[range_key])))
    return found


def build_passages(
    diff: JSON, baseline: Transcript, book: Transcript, agenda: list[JSON], seed: int = REVIEW_SEED
) -> tuple[list[Passage], list[KeyEntry]]:
    """The reviewer-facing passages (in time order) and the key that resolves A and B."""
    raw = diff.get("passages")
    if not isinstance(raw, list) or not raw:
        raise ReviewError("the diff file has no passages")
    ids = [p["id"] for p in raw]
    if len(set(ids)) != len(ids):
        raise ReviewError("the diff file repeats a passage id")
    base_index, book_index = _Words(baseline), _Words(book)
    mapping = assign_versions(raw, seed)
    starts, titles = section_starts(0.0, agenda) if agenda else ([], [])
    ordered = sorted(raw, key=lambda p: (p["start"], p["id"]))
    passages: list[Passage] = []
    key: list[KeyEntry] = []
    for number, p in enumerate(ordered, start=1):
        base = build_version(base_index, tuple(p["baseline_token_range"]),
                             _other_words(base_index, raw, "baseline_token_range", p["id"]))
        keyed = build_version(book_index, tuple(p["book_token_range"]),
                              _other_words(book_index, raw, "book_token_range", p["id"]))
        _check_text(base, p["baseline_text"], p["id"], "baseline")
        _check_text(keyed, p["book_text"], p["id"], "key-term run")
        first, second = mapping[p["id"]]
        by_run = {RUN_BASELINE: base, RUN_BOOK: keyed}
        pid = opaque_id(seed, p["id"])
        agenda_title = titles[max(0, bisect_right(starts, p["start"]) - 1)] if starts else ""
        passages.append(Passage(pid, number, float(p["start"]), _group_of(p), agenda_title,
                                by_run[first], by_run[second]))
        key.append(KeyEntry(pid, p["id"], fmt_clock(p["start"]), _group_of(p), first, second,
                            tuple(sorted(p.get("terms", {})))))
    if len({k.id for k in key}) != len(key):
        raise ReviewError("opaque id collision; choose another seed")
    return passages, key


def page_hash(passages: list[Passage]) -> str:
    """A hash of everything the reviewer sees, including which text is A and which is B."""
    payload = json.dumps([asdict(p) for p in passages], sort_keys=True, ensure_ascii=True)
    return _digest(f"{PAGE_FORMAT}:{payload}")[:16]


# Contrast on #ffffff: #1a1a1a 17.40:1, #3d3d3d 10.86:1, #0b4f9c 8.04:1 (text and non-text); #767676 only
# for decorative rules. Same palette as the transcript pages (render.py).
CSS = """
*, *::before, *::after { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { font-family: system-ui, sans-serif; font-size: 1.125rem; line-height: 1.6; color: #1a1a1a;
       background: #ffffff; max-width: 60rem; margin: 0 auto; padding: 1rem; overflow-wrap: anywhere; }
[hidden] { display: none !important; }
a { color: #0b4f9c; }
.skip { position: absolute; left: -999px; top: 0; }
.skip:focus { left: 1rem; top: 1rem; background: #ffffff; padding: .5rem 1rem; outline: 3px solid #0b4f9c; z-index: 10; }
.vh { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden;
      clip: rect(0 0 0 0); clip-path: inset(50%); white-space: nowrap; border: 0; }
:focus-visible { outline: 3px solid #0b4f9c; outline-offset: 2px; }
h1 { font-size: 1.75rem; line-height: 1.25; }
h2 { margin-top: 2rem; border-bottom: 1px solid #767676; }
h3 { font-size: 1.25rem; margin: 0 0 .25rem; }
h4 { font-size: 1.125rem; margin: 0 0 .25rem; }
.panel { border: 2px solid #1a1a1a; padding: .75rem 1rem; margin: 1rem 0; }
.panel ul { margin: .5rem 0; padding-left: 1.25rem; }
.passage { border-top: 3px solid #1a1a1a; margin-top: 2rem; padding-top: .75rem; }
time { font-variant-numeric: tabular-nums; }
.meta { margin: 0 0 .5rem; color: #3d3d3d; }
.tag { display: inline-block; border: 1px solid #1a1a1a; background: #f0f0f0; color: #1a1a1a;
       padding: .1rem .5rem; font-size: 1rem; margin-right: .5rem; }
.versions { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr)); gap: 1rem; }
.version { border: 2px solid #3d3d3d; padding: .5rem .75rem; min-width: 0; }
.version p { margin: .25rem 0; }
.chgd { font-size: 1rem; color: #3d3d3d; }
mark.chg { background: transparent; color: inherit; font-weight: 700; text-decoration: underline;
           text-decoration-thickness: .12em; text-underline-offset: .18em; }
.oth { font-style: italic; text-decoration: underline dotted; text-underline-offset: .18em; }
fieldset { border: 2px solid #3d3d3d; margin: 1rem 0 .5rem; padding: .5rem .75rem; min-width: 0; }
legend { font-weight: 700; padding: 0 .25rem; }
.choice { display: flex; align-items: center; gap: .5rem; min-height: 2.75rem; }
.choice input { width: 1.5rem; height: 1.5rem; margin: 0; flex: none; accent-color: #0b4f9c; }
.choice label { flex: 1; padding: .25rem 0; }
.note label { display: block; font-weight: 700; margin: .5rem 0 .25rem; }
textarea { display: block; width: 100%; min-height: 4.5rem; font: inherit; color: #1a1a1a; background: #ffffff;
           border: 2px solid #3d3d3d; padding: .4rem; }
button { font: inherit; min-height: 2.75rem; min-width: 2.75rem; padding: .4rem 1rem; color: #ffffff;
         background: #0b4f9c; border: 2px solid #0b4f9c; border-radius: .25rem; cursor: pointer; margin: .25rem .5rem .25rem 0; }
button.quiet { color: #0b4f9c; background: #ffffff; }
input[type="file"] { font: inherit; max-width: 100%; min-height: 2.75rem; }
input[type="file"]::file-selector-button { font: inherit; min-height: 2.75rem; padding: .4rem 1rem; margin-right: .75rem;
  color: #ffffff; background: #0b4f9c; border: 2px solid #0b4f9c; border-radius: .25rem; cursor: pointer; }
.audio-ctl { margin-top: .5rem; }
#audio-player { display: block; width: 100%; margin-top: .5rem; }
"""

JS = """
(function () {
  "use strict";
  var main = document.getElementById("main");
  var pageHash = main.getAttribute("data-page-hash");
  var storageKey = "asr-review-answers-" + pageHash;
  var store = {};
  var passages = Array.prototype.slice.call(document.querySelectorAll("article.passage"));
  var progress = document.getElementById("progress");
  var notice = document.getElementById("notice");

  function say(text) { notice.textContent = text; }

  function load() {
    try {
      var raw = window.localStorage.getItem(storageKey);
      var parsed = raw ? JSON.parse(raw) : null;
      if (parsed && typeof parsed === "object") { store = parsed; }
    } catch (e) { say("This browser would not let the page read saved answers. Use the download button to keep them."); }
  }

  function save() {
    try { window.localStorage.setItem(storageKey, JSON.stringify(store)); }
    catch (e) { say("This browser would not save your answers. Use the download button to keep them."); }
  }

  function answeredCount() {
    return passages.filter(function (p) { return store[p.id] && store[p.id].verdict; }).length;
  }

  function showProgress() {
    progress.textContent = answeredCount() + " of " + passages.length + " answered";
  }

  function restore() {
    passages.forEach(function (p) {
      var entry = store[p.id];
      if (!entry) { return; }
      if (entry.verdict) {
        var radio = p.querySelector('input[type="radio"][value="' + entry.verdict + '"]');
        if (radio) { radio.checked = true; }
      }
      if (entry.note) { p.querySelector("textarea").value = entry.note; }
    });
  }

  function entryFor(id) {
    if (!store[id]) { store[id] = {verdict: "", note: "", answered_at: ""}; }
    return store[id];
  }

  document.addEventListener("change", function (ev) {
    var t = ev.target;
    var article = t.closest("article.passage");
    if (!article || t.type !== "radio") { return; }
    var entry = entryFor(article.id);
    entry.verdict = t.value;
    entry.answered_at = new Date().toISOString();
    save();
    showProgress();
  });

  document.addEventListener("input", function (ev) {
    var t = ev.target;
    var article = t.closest("article.passage");
    if (!article || t.tagName !== "TEXTAREA") { return; }
    entryFor(article.id).note = t.value;
    save();
  });

  function exportAnswers() {
    var answers = [];
    passages.forEach(function (p) {
      var e = store[p.id];
      if (e && (e.verdict || e.note)) {
        answers.push({id: p.id, verdict: e.verdict || "", note: e.note || "", answered_at: e.answered_at || ""});
      }
    });
    var out = {format: "%(answers_format)s", page_hash: pageHash, exported_at: new Date().toISOString(), answers: answers};
    var blob = new Blob([JSON.stringify(out, null, 2)], {type: "application/json"});
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = "review-answers-" + pageHash + ".json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    say("Your answers were downloaded as a JSON file. It holds only your answers, not which version is which.");
  }

  function clearAll() {
    if (!window.confirm("Clear all answers on this page? This cannot be undone.")) { return; }
    store = {};
    try { window.localStorage.removeItem(storageKey); } catch (e) { /* nothing saved to remove */ }
    passages.forEach(function (p) {
      Array.prototype.forEach.call(p.querySelectorAll('input[type="radio"]'), function (r) { r.checked = false; });
      p.querySelector("textarea").value = "";
    });
    showProgress();
    say("All answers were cleared.");
  }

  var audio = document.getElementById("audio-player");
  var fileInput = document.getElementById("audio-file");
  var objectUrl = null;

  fileInput.addEventListener("change", function () {
    var file = fileInput.files && fileInput.files[0];
    if (!file) { return; }
    if (objectUrl) { URL.revokeObjectURL(objectUrl); }
    objectUrl = URL.createObjectURL(file);
    audio.src = objectUrl;
    audio.hidden = false;
    say("Audio loaded. It stays on this computer and is not uploaded.");
  });

  document.addEventListener("click", function (ev) {
    var button = ev.target.closest("button[data-act]");
    if (!button) { return; }
    var act = button.getAttribute("data-act");
    if (act === "export") { exportAnswers(); return; }
    if (act === "clear") { clearAll(); return; }
    if (!audio.src) { say("Load the meeting audio file first (section: Audio)."); return; }
    if (act === "stop") { audio.pause(); return; }
    audio.currentTime = Math.max(0, Number(button.getAttribute("data-t")) - 5);
    var started = audio.play();
    if (started && started.catch) { started.catch(function () { say("The audio could not be played."); }); }
  });

  Array.prototype.forEach.call(document.querySelectorAll("[data-js-only]"), function (el) { el.hidden = false; });
  load();
  restore();
  showProgress();
})();
""" % {"answers_format": ANSWERS_FORMAT}

_BODY = """<a class="skip" href="#passages">Skip to the passages</a>
<header>
<h1>Review of changed passages</h1>
<p>{{ meeting }}</p>
</header>
<main id="main" tabindex="-1" data-page-hash="{{ page_hash }}">
<noscript><p class="panel">JavaScript is off. You can still read every passage and pick answers, but saving your answers, the download button, the progress count and the audio player all need JavaScript.</p></noscript>
<section aria-labelledby="how">
<h2 id="how">How this works</h2>
<div class="panel">
<p>The {{ passages|length }} passages below are places where two automatic transcripts of the same meeting differ. For each one you see Version A and Version B. Which transcript produced which version is hidden on purpose, and neither version is assumed to be better. Please judge each passage by what was actually said, and listen to the audio if you can.</p>
<ul>
<li>The time is where the passage starts in the recording (hours:minutes:seconds). Speaker labels are not shown, because the speaker labels in automatic transcripts are not reliable.</li>
<li>Words that differ between the two versions are <mark class="chg">bold and underlined</mark>, and they are also written out under each version as "Changed words". Where one version has no word at the marked point, it says so.</li>
<li><span class="oth">Italic words with a dotted underline</span> also differ between the versions, but they belong to a separate nearby passage. Judge them there.</li>
<li>The tag "contains a listed term" or "other change" only groups the passages. It says nothing about which version is right.</li>
<li>Choose one answer per passage. The note box is optional.</li>
</ul>
</div>
</section>
<section aria-labelledby="audio" data-js-only hidden>
<h2 id="audio">Audio (optional)</h2>
<p><label for="audio-file">Load the meeting audio file from your computer</label></p>
<p><input type="file" id="audio-file" accept="audio/*,.mp3,.m4a,.wav,.mp4"></p>
<p>The file is played in this page from your own computer. It is not uploaded, and this page makes no network requests. Without it, use the times to find each passage.</p>
<audio id="audio-player" controls hidden></audio>
</section>
<section aria-labelledby="progress-heading">
<h2 id="progress-heading">Your progress</h2>
<p id="progress" aria-live="polite">{{ passages|length }} passages to review</p>
<p id="notice" role="status"></p>
<p data-js-only hidden>
<button type="button" data-act="export">Download my answers (JSON)</button>
<button type="button" class="quiet" data-act="clear">Clear all answers</button>
</p>
</section>
<section aria-labelledby="passages">
<h2 id="passages">Passages</h2>
{% for p in passages %}<article class="passage" id="{{ p.id }}" aria-labelledby="{{ p.id }}-h">
<h3 id="{{ p.id }}-h">Passage {{ p.number }} of {{ passages|length }}, at <time datetime="{{ p.iso }}">{{ p.clock }}</time></h3>
<p class="meta"><span class="tag">Group: {{ group_text[p.group] }}</span>{% if p.agenda %} Agenda item: {{ p.agenda }}{% endif %}</p>
<div class="versions">
{% for label, v in (("A", p.a), ("B", p.b)) %}<section class="version" aria-labelledby="{{ p.id }}-{{ label|lower }}">
<h4 id="{{ p.id }}-{{ label|lower }}">Version {{ label }}</h4>
<p>{% for kind, text in v.parts %}{% if not loop.first %} {% endif %}{% if kind == "chg" %}<mark class="chg"><span class="vh">[changed words: </span>{{ text }}<span class="vh">]</span></mark>{% elif kind == "oth" %}<span class="oth"><span class="vh">[changed in a nearby passage: </span>{{ text }}<span class="vh">]</span></span>{% elif kind == "gap" %}<mark class="chg"><span class="vh">[changed: </span>(no word here)<span class="vh">]</span></mark>{% else %}{{ text }}{% endif %}{% endfor %}</p>
<p class="chgd">{% if v.changed %}Changed words: &ldquo;{{ v.changed }}&rdquo;{% else %}Changed words: none; this version has no word at the marked point{% endif %}</p>
</section>
{% endfor %}</div>
<fieldset>
<legend>Which version is right? Passage {{ p.number }}</legend>
{% for value, text in verdicts %}<div class="choice"><input type="radio" name="{{ p.id }}-verdict" id="{{ p.id }}-v-{{ value }}" value="{{ value }}"><label for="{{ p.id }}-v-{{ value }}">{{ text }}</label></div>
{% endfor %}</fieldset>
<div class="note">
<label for="{{ p.id }}-note">Correct wording or note (optional)<span class="vh"> for passage {{ p.number }}</span></label>
<textarea id="{{ p.id }}-note" name="{{ p.id }}-note" rows="3"></textarea>
</div>
<p class="audio-ctl" data-js-only hidden>
<button type="button" class="quiet" data-act="play" data-t="{{ p.seconds }}">Play from 5 seconds before<span class="vh"> passage {{ p.number }}</span></button>
<button type="button" class="quiet" data-act="stop">Stop<span class="vh"> audio</span></button>
</p>
</article>
{% endfor %}</section>
</main>
<footer>
<p>This page was generated from local files and makes no network requests. Answers stay in this browser until you download them.</p>
</footer>
"""

_VERDICT_LABELS = (
    ("a", "Version A is right"),
    ("b", "Version B is right"),
    ("both_wrong", "Both are wrong (type the correct wording below)"),
    ("both_ok", "Both are acceptable"),
    ("cannot_tell", "Cannot tell from the audio"),
)

_ENV = Environment(autoescape=True)
_BODY_TEMPLATE = _ENV.from_string(_BODY)


def _csp_hash(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


def content_security_policy() -> str:
    """No external origin anywhere; inline CSS and JS are allowed by hash only; blob: for audio only."""
    return (f"default-src 'none'; script-src {_csp_hash(JS)}; style-src {_csp_hash(CSS)}; "
            "media-src blob:; base-uri 'none'; form-action 'none'")


def render_review_page(passages: list[Passage]) -> str:
    body = _BODY_TEMPLATE.render(passages=passages, meeting=MEETING_TITLE, page_hash=page_hash(passages),
                                 group_text=GROUP_TEXT, verdicts=_VERDICT_LABELS)
    title = _ENV.from_string("{{ t }}").render(t=f"Review of changed passages: {MEETING_TITLE}")
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{content_security_policy()}">\n'
        f"<title>{title}</title>\n<style>{CSS}</style>\n</head>\n<body>\n{body}"
        f"<script>{JS}</script>\n</body>\n</html>\n"
    )


def key_document(key: list[KeyEntry], passages: list[Passage], seed: int, runs: dict[str, str]) -> JSON:
    return {
        "format": KEY_FORMAT,
        "page_hash": page_hash(passages),
        "seed": seed,
        "runs": runs,
        "passages": [asdict(k) for k in key],
    }


def _load_transcript(path: Path) -> Transcript:
    return Transcript.from_dict(json.loads(path.read_text()))


def write_review(run_dir: Path, baseline_dir: Path, agenda: list[JSON], seed: int = REVIEW_SEED,
                 replace: bool = False) -> tuple[Path, Path, int]:
    """Write review.html and review-key.json next to the key-term run's files; never touches the rest."""
    diff = json.loads((run_dir / "diff-vs-baseline.json").read_text())
    passages, key = build_passages(diff, _load_transcript(baseline_dir / "normalized.json"),
                                   _load_transcript(run_dir / "normalized.json"), agenda, seed)
    key_path, html_path = run_dir / "review-key.json", run_dir / "review.html"
    document = key_document(key, passages, seed, {RUN_BASELINE: baseline_dir.name, RUN_BOOK: run_dir.name})
    if key_path.exists() and not replace:
        existing = json.loads(key_path.read_text()).get("page_hash")
        if existing != document["page_hash"]:
            raise ReviewError(
                f"{key_path} belongs to a different page (hash {existing}); answers saved for it would no "
                "longer tally. Pass --replace to overwrite both files."
            )
    key_path.write_text(json.dumps(document, indent=2) + "\n")
    html_path.write_text(render_review_page(passages))
    return html_path, key_path, len(passages)


# ---------------------------------------------------------------------------------------------------
# Tally

OUTCOMES = (
    ("book_right", "book run right"),
    ("baseline_right", "baseline right"),
    ("both_wrong", "both wrong"),
    ("both_ok", "both acceptable"),
    ("cannot_tell", "cannot tell"),
    ("unanswered", "unanswered"),
)


@dataclass(frozen=True)
class Correction:
    time: str
    group: str
    verdict: str
    note: str


@dataclass(frozen=True)
class Tally:
    counts: dict[str, dict[str, int]]  # group -> outcome -> count
    totals: dict[str, int]  # group -> passages
    corrections: list[Correction]
    runs: dict[str, str]


def resolve_outcome(verdict: str, entry: JSON) -> str:
    """The outcome of one answer once Version A and B are resolved to runs."""
    if verdict in ("a", "b"):
        return "baseline_right" if entry[verdict] == RUN_BASELINE else "book_right"
    if verdict in ("both_wrong", "both_ok", "cannot_tell"):
        return verdict
    return "unanswered"


def _parse_answers(answers: JSON, key: JSON) -> dict[str, tuple[str, str]]:
    if answers.get("format") != ANSWERS_FORMAT:
        raise ReviewError(f"the answers file is not an {ANSWERS_FORMAT} export")
    if answers.get("page_hash") != key.get("page_hash"):
        raise ReviewError(
            f"refusing to tally: the answers were saved for page {answers.get('page_hash')!r} but the key "
            f"is for page {key.get('page_hash')!r}. Use the key file generated together with that page."
        )
    entries = answers.get("answers")
    if not isinstance(entries, list):
        raise ReviewError("the answers file has no 'answers' list")
    known = {p["id"] for p in key["passages"]}
    parsed: dict[str, tuple[str, str]] = {}
    for item in entries:
        if not isinstance(item, dict) or item.get("id") not in known:
            raise ReviewError(f"answer for an id that is not in the key: {item!r:.80}")
        if item["id"] in parsed:
            raise ReviewError(f"two answers for the same passage id {item['id']}")
        verdict = item.get("verdict") or ""
        if verdict and verdict not in VERDICTS:
            raise ReviewError(f"unknown verdict {verdict!r} for passage id {item['id']}")
        note = item.get("note")
        parsed[item["id"]] = (verdict, note if isinstance(note, str) else "")
    return parsed


def tally(answers: JSON, key: JSON) -> Tally:
    given = _parse_answers(answers, key)
    counts = {g: dict.fromkeys((o for o, _ in OUTCOMES), 0) for g in (GROUP_LISTED, GROUP_OTHER)}
    totals = dict.fromkeys(counts, 0)
    corrections: list[Correction] = []
    for entry in key["passages"]:
        group = entry["group"]
        verdict, note = given.get(entry["id"], ("", ""))
        totals[group] += 1
        counts[group][resolve_outcome(verdict, entry)] += 1
        if note.strip():
            corrections.append(Correction(entry["time"], group, verdict, " ".join(note.split())))
    corrections.sort(key=lambda c: c.time)
    return Tally(counts, totals, corrections, dict(key.get("runs", {})))


def _line(counts: dict[str, int]) -> str:
    return ", ".join(f"{label}: {counts[name]}" for name, label in OUTCOMES)


def format_tally(result: Tally) -> str:
    total = sum(result.totals.values())
    unanswered = sum(c["unanswered"] for c in result.counts.values())
    overall = {name: sum(c[name] for c in result.counts.values()) for name, _ in OUTCOMES}
    runs = result.runs
    lines = [
        f"Review tally: {total - unanswered} of {total} passages answered.",
        f"These are one reviewer's judgments on {total} passages that differ between two runs. They are not an "
        f"accuracy rate over the transcript, and no improvement is claimed. {SPOT_TERMS_NOTE}, so the "
        "spot-term results are partly in-sample.",
        f"baseline = {runs.get(RUN_BASELINE, 'the baseline run')} (no key terms); "
        f"book run = {runs.get(RUN_BOOK, 'the key-term run')} (with the key-term list).",
        "",
    ]
    for group in (GROUP_LISTED, GROUP_OTHER):
        lines += [f"{GROUP_TEXT[group].capitalize()} ({result.totals[group]} passages):",
                  f"  {_line(result.counts[group])}"]
    lines += [f"All passages ({total}):", f"  {_line(overall)}", ""]
    if result.corrections:
        lines.append(f"Notes and corrections typed by the reviewer ({len(result.corrections)}):")
        for c in result.corrections:
            kind = "correction" if c.verdict == "both_wrong" else "note"
            lines.append(f"  {c.time} [{GROUP_TEXT[c.group]}] {kind}: {c.note}")
    else:
        lines.append("No notes or corrections were typed.")
    return "\n".join(lines)


def tally_files(answers_path: Path, key_path: Path) -> str:
    try:
        answers = json.loads(answers_path.read_text())
        key = json.loads(key_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ReviewError(f"cannot read the answers or key file: {exc}") from exc
    if not isinstance(answers, dict) or not isinstance(key, dict) or key.get("format") != KEY_FORMAT:
        raise ReviewError("the answers file or the key file has the wrong shape")
    return format_tally(tally(answers, key))
