import { formatDate, formatDateTime, formatLek, formatNumber, formatPercent, MISSING } from "./format";

// Display uses no-break spaces (U+00A0); compare against plain spaces for readability.
const NBSP = String.fromCharCode(0xa0); // no-break space
const plain = (s: string) => s.split(NBSP).join(" ");

describe("Albanian formats", () => {
  it("formats lek amounts with space thousands separators", () => {
    expect(plain(formatLek(57979621))).toBe("57 979 621 lekë");
    expect(plain(formatLek(999))).toBe("999 lekë");
    expect(plain(formatLek(1000))).toBe("1 000 lekë");
    expect(plain(formatLek(-2500000))).toBe("-2 500 000 lekë");
  });

  it("never breaks a number across lines", () => {
    expect(formatLek(57979621)).not.toContain(" ");
    expect(formatLek(57979621)).toContain(NBSP);
  });

  it("uses a decimal comma", () => {
    expect(plain(formatNumber(1234.5, 1))).toBe("1 234,5");
    expect(formatPercent(0.954, 1)).toBe("95,4%");
  });

  it("formats dates as dd.mm.yyyy without timezone shifts", () => {
    expect(formatDate("2024-03-15")).toBe("15.03.2024");
    expect(formatDate("2016-01-01")).toBe("01.01.2016");
    expect(formatDateTime(new Date(2024, 2, 15, 9, 5))).toBe("15.03.2024, 09:05");
  });

  it("keeps missing values visibly missing (never 0)", () => {
    expect(formatLek(null)).toBe(MISSING);
    expect(formatNumber(undefined)).toBe(MISSING);
    expect(formatDate(null)).toBe(MISSING);
    expect(formatDate("not a date")).toBe(MISSING);
  });
});
