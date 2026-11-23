// Registers jest-dom matchers (toBeInTheDocument, ...) on vitest's `expect`.
// Windows note: run tests from a path with an upper-case drive letter (C:\...);
// a lower-case "c:\" cwd makes Node load two vitest instances and the matchers vanish.
import "@testing-library/jest-dom/vitest";
