import { check } from "./check.js";
import { examples } from "./examples.js";

const example = document.querySelector("#example");
const policy = document.querySelector("#policy");
const answer = document.querySelector("#answer");
const results = document.querySelector("#results");
const toggle = document.querySelector("#toggle");
let showJSON = false;

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

// A line number alone can't tell us how far to scroll when text wraps.
// Measure the text above the selection at the editor's current width.
function scrollToPassage(start) {
  if (policy.scrollHeight <= policy.clientHeight) return;
  const measure = policy.cloneNode();
  measure.removeAttribute("id");
  measure.style.cssText = "position:absolute; visibility:hidden; height:0; overflow-y:scroll";
  measure.style.width = policy.offsetWidth + "px";
  measure.value = policy.value.slice(0, start + 1);
  policy.after(measure);
  policy.scrollTop = measure.scrollHeight - policy.clientHeight / 2;
  measure.remove();
}

function citation({ line, text }) {
  const button = element("button", "Line " + line, "citation");
  button.title = "Select this passage in the policy";
  button.onclick = () => {
    const previous = policy.value.split("\n").slice(0, line - 1);
    const start = policy.value.indexOf(text, previous.join("\n").length);
    policy.setSelectionRange(start, start + text.length);
    policy.focus();
    scrollToPassage(start);
  };
  const source = element("p", "", "source");
  source.append(button, element("span", text));
  return source;
}

function review({ verdict, text, reason, evidence, edit }, start) {
  const row = element("article", "", verdict);
  row.append(element("h3", verdict), element("p", text, "claim"));
  if (text !== evidence[0]?.text || verdict !== "supported") {
    row.append(element("p", reason, "reason"));
  }
  row.append(...evidence.map(citation));
  if (edit) {
    const button = element("button", "Try " + edit.from + " → " + edit.to, "edit");
    button.title = "The checker supports this edit. " + edit.text;
    button.onclick = () => {
      answer.setRangeText(edit.text, start, start + text.length, "select");
      answer.focus();
      render();
    };
    row.append(button);
  }
  return row;
}

function render() {
  const result = check(policy.value, answer.value);
  const { claims, missing } = result;
  const count = claims.length + (claims.length === 1 ? " claim" : " claims");
  document.querySelector("#count").textContent = count + (missing.length ? " · " + missing.length + " missing" : "");

  results.replaceChildren();
  if (showJSON) {
    results.append(element("pre", JSON.stringify(result, null, 2)));
    return;
  }
  if (!claims.length) results.append(element("p", "Enter an answer to check its claims.", "empty"));
  let cursor = 0;
  for (const claim of claims) {
    const start = answer.value.indexOf(claim.text, cursor);
    results.append(review(claim, start));
    cursor = start + claim.text.length;
  }
  if (missing.length) {
    const row = element("article", "", "missing");
    row.append(element("h3", "Required but missing"), ...missing.map(citation));
    results.append(row);
  }
}

function loadExample() {
  const sample = examples[example.selectedIndex];
  policy.value = sample.policy;
  answer.value = sample.answer;
  render();
}

for (const sample of examples) example.add(new Option(sample.name));
example.onchange = loadExample;
document.querySelector("#reset").onclick = loadExample;
policy.oninput = answer.oninput = render;
toggle.onclick = () => {
  showJSON = !showJSON;
  toggle.textContent = showJSON ? "View claims" : "View JSON";
  render();
};

loadExample();
