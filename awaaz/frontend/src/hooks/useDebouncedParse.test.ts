import { describe, expect, it } from "vitest";
import { mergeParsedFields } from "./useDebouncedParse";

type Fields = {
  title: string;
  description: string;
  urgency: string | null;
  affected_count: number | null;
};

describe("mergeParsedFields", () => {
  const current: Fields = {
    title: "My own title",
    description: "The original spoken words",
    urgency: "low",
    affected_count: 2,
  };

  it("fills fields the resident has not edited", () => {
    const result = mergeParsedFields(current, {
      title: "Parsed title",
      urgency: "high",
      affected_count: 9,
    }, new Set());

    expect(result).toEqual({
      title: "Parsed title",
      description: "The original spoken words",
      urgency: "high",
      affected_count: 9,
    });
  });

  it("keeps fields the resident has edited and preserves the transcript", () => {
    const result = mergeParsedFields(current, {
      title: "Parsed title",
      description: "Parsed replacement for the transcript",
      urgency: "high",
    }, new Set<keyof Fields>(["title", "description"]));

    expect(result.title).toBe("My own title");
    expect(result.description).toBe("The original spoken words");
    expect(result.urgency).toBe("high");
  });

  it("ignores fields the parser did not return", () => {
    const result = mergeParsedFields(current, {
      title: undefined,
      affected_count: null,
    }, new Set());

    expect(result.title).toBe("My own title");
    expect(result.affected_count).toBeNull();
  });
});
