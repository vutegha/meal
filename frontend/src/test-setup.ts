import "@testing-library/jest-dom/vitest";
import "fake-indexeddb/auto";
import "./i18n";
window.scrollTo = () => {};
Element.prototype.scrollIntoView = () => {};
