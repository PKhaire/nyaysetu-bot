"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const sandbox = {
  document: {
    addEventListener() {},
    createElement() { return { textContent: "", value: "", selected: false }; },
  },
  window: { confirm: () => false },
  console,
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync("static/admin.js", "utf8") + `
globalThis.subject = { state, elements, populateAdvocateOptions, displayClientLanguage, saveAppointment };
`, sandbox);
const { state, elements, populateAdvocateOptions, displayClientLanguage, saveAppointment } = sandbox.subject;
state.selected = { category: "Family", district: "Pune", whatsapp_language: "mr", advocate_id: null };
state.advocates = [
  { id: 1, name: "Cross District", category: "Family", district: "Nashik", languages: "English", assignment_eligible: true },
  { id: 2, name: "Unverified", category: "Family", district: "Pune", assignment_eligible: false },
  { id: 3, name: "Other Category", category: "Criminal", district: "Pune", assignment_eligible: true },
];
elements.dialogAdvocate = { value: "1", replaceChildren(...options) { this.options = options; } };
elements.dialogStatus = { value: "ASSIGNED" };
elements.dialogNotes = { value: "" };
populateAdvocateOptions();
assert.equal(elements.dialogAdvocate.options.length, 2);
assert.match(elements.dialogAdvocate.options[1].textContent, /Nashik.*English/);
assert.equal(displayClientLanguage("mr"), "Marathi");
assert.equal(displayClientLanguage("hi"), "Hindi / Hinglish");
let prompts = [];
sandbox.window.confirm = (message) => { prompts.push(message); return false; };
saveAppointment({ preventDefault() {} }).then(() => {
  assert.equal(prompts.length, 1);
  assert.match(prompts[0], /Nashik.*Pune/);
  prompts = [];
  sandbox.window.confirm = (message) => { prompts.push(message); return prompts.length === 1; };
  return saveAppointment({ preventDefault() {} });
}).then(() => {
  assert.equal(prompts.length, 2);
  assert.match(prompts[1], /Marathi.*English/);
  console.log("Assignment selector and confirmation checks passed");
}).catch((error) => { console.error(error); process.exitCode = 1; });
