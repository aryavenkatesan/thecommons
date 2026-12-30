import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import source from "../../../broadcastExtension/content.js?raw";
import type { FillAckSummary } from "../hooks/useExtension";

// These run the extension's real content.js against a small page.
type Field = {
  selector: string;
  type: string;
  value: string;
  label: string;
  required?: boolean;
};

const fill = async (html: string, fields: Field[]): Promise<FillAckSummary> => {
  document.body.innerHTML = html;
  let start: (msg: unknown) => void = () => {};
  const sent = new Promise<FillAckSummary>((done) => {
    vi.stubGlobal("chrome", {
      runtime: {
        onMessage: { addListener: (fn: typeof start) => (start = fn) },
        sendMessage: (msg: { summary: FillAckSummary }) => done(msg.summary),
      },
    });
  });
  new Function(source)();
  start({ type: "commons-fill", recipe: { fields } });
  await vi.runAllTimersAsync();
  return sent;
};

const banner = () => document.getElementById("commons-broadcast-banner")?.textContent;
const title: Field = { selector: "#title", type: "text", value: "Jazz", label: "Title" };

beforeEach(() => {
  vi.useFakeTimers();
  vi.spyOn(console, "warn").mockImplementation(() => {});
  vi.spyOn(console, "error").mockImplementation(() => {});
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  document.getElementById("commons-broadcast-banner")?.remove();
  delete (window as { __commonsBroadcastRan?: boolean }).__commonsBroadcastRan;
});

describe("extension fill report", () => {
  it("reports success when every field was filled", async () => {
    const summary = await fill('<input id="title">', [title]);
    expect(summary).toMatchObject({ ok: true, fieldsTotal: 1, fieldsFailed: 0 });
    expect(document.querySelector<HTMLInputElement>("#title")?.value).toBe("Jazz");
  });

  it("reports failure when the page has none of the form", async () => {
    const summary = await fill("<p>Calendar not found.</p>", [title]);
    expect(summary).toMatchObject({ ok: false, fieldsFailed: 1, failedFields: ["Title"] });
    expect(summary.error).toMatch(/form was not found/);
  });

  it.each([
    "text",
    "date",
    "checkbox",
    "file",
    "froala",
    "select2",
    "select2_multi",
    "react_select",
    "select_multi",
    "terms",
    "manual_widget",
  ])("names a missing %s field", async (type) => {
    const gone = { selector: "#gone", type, value: "x", label: "Gone" };
    const summary = await fill('<input id="title">', [title, gone]);
    expect(summary).toMatchObject({ ok: false, fieldsFailed: 1, failedFields: ["Gone"] });
    expect(banner()).toContain("check these yourself: Gone.");
  });

  it("reports a dropdown that doesn't offer the value", async () => {
    const summary = await fill('<select id="s"><option value="a">A</option></select>', [
      { selector: "#s", type: "select", value: "b", label: "Kind" },
    ]);
    expect(summary.failedFields).toEqual(["Kind"]);
  });

  it("picks every choice in a multiple-choice list, and only those", async () => {
    const html =
      '<select id="s" multiple><option value="1" selected><option value="2"><option value="3"></select>';
    const field = { selector: "#s", type: "select_multi", value: "2,3", label: "Kinds" };
    expect(await fill(html, [field])).toMatchObject({ ok: true });
    const picked = document.querySelector<HTMLSelectElement>("#s")!.selectedOptions;
    expect([...picked].map((o) => o.value)).toEqual(["2", "3"]);

    delete (window as { __commonsBroadcastRan?: boolean }).__commonsBroadcastRan;
    const summary = await fill(html, [{ ...field, value: "2,9" }]);
    expect(summary.failedFields).toEqual(["Kinds"]);
  });

  it("runs the form's own click handler when ticking a choice", async () => {
    const clicked = vi.fn();
    document.body.addEventListener("click", clicked, { once: true });
    await fill('<input id="pm" type="radio">', [
      { selector: "#pm", type: "radio", value: "true", label: "PM" },
    ]);
    expect(clicked).toHaveBeenCalledOnce();
    expect(document.querySelector<HTMLInputElement>("#pm")?.checked).toBe(true);
  });

  it("reports a time the form refused to keep", async () => {
    const summary = await fill('<input id="t" type="time">', [
      { selector: "#t", type: "time", value: "7:00 pm", label: "Start" },
    ]);
    expect(summary.failedFields).toEqual(["Start"]);
  });

  it("leaves a required field with nothing to put in it for a person", async () => {
    await fill('<input id="email">', [
      { selector: "#email", type: "text", value: "", label: "Your email", required: true },
    ]);
    expect(banner()).toContain("Left for you: Your email.");
  });

  it("reports an image that could not be uploaded", async () => {
    const summary = await fill('<input id="img" type="file">', [
      { selector: "#img", type: "file", value: "https://example.com/a.jpg", label: "Image" },
    ]);
    expect(summary).toMatchObject({ ok: false, imageOk: false, failedFields: ["Image"] });
  });

  it("does not pick an unrelated entry from a search list", async () => {
    const clicked = vi.fn();
    document.body.addEventListener("mouseup", clicked);
    const summary = await fill(
      `<select id="venue"></select><div class="select2-dropdown">
         <input class="select2-search__field"><ul>
         <li class="select2-results__option">No results found</li></ul></div>`,
      [{ selector: "#venue", type: "select2", value: "Acme Hall", label: "Venue" }],
    );
    document.body.removeEventListener("mouseup", clicked);
    expect(summary.failedFields).toEqual(["Venue"]);
    expect(clicked).not.toHaveBeenCalled();
  });

  it("lists fields left for a person without calling them failures", async () => {
    const summary = await fill('<select id="c"></select>', [
      { selector: "#c", type: "manual_widget", value: "", label: "Category" },
    ]);
    expect(summary.ok).toBe(true);
    expect(banner()).toContain("Left for you: Category.");
  });
});
