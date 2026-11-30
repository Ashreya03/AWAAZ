import { describe, expect, it } from "vitest";
import en from "./en.json";
import hi from "./hi.json";
import te from "./te.json";

describe("AWAAZ interface translations", () => {
  it("keeps English, Hindi, and Telugu catalogs in sync", () => {
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
    expect(Object.keys(te).sort()).toEqual(Object.keys(en).sort());
  });

  it("provides translated critical reporting and verification steps", () => {
    for (const key of ["newComplaint", "transcript", "location", "review", "submit", "status_awaiting_citizen", "confirmFix", "disputeFix"]) {
      expect(en[key as keyof typeof en]).not.toBe(hi[key as keyof typeof hi]);
      expect(en[key as keyof typeof en]).not.toBe(te[key as keyof typeof te]);
    }
  });

  it("translates the voice-first and auth strings in every language", () => {
    for (const key of ["speakHere", "speakHint", "readBack", "reviewCard", "useMyLocation", "demoAccounts", "identifier", "myReports", "landmark"]) {
      expect(en[key as keyof typeof en]).not.toBe(hi[key as keyof typeof hi]);
      expect(en[key as keyof typeof en]).not.toBe(te[key as keyof typeof te]);
    }
  });
});
