import { parse } from "csv-parse/sync";

export default function (eleventyConfig) {
  eleventyConfig.addPassthroughCopy("style.css");
  eleventyConfig.addDataExtension("csv", (contents) => {
    const rows = parse(contents, {
      columns: true,
      bom: true,
      skip_empty_lines: true,
      trim: true
    });
    return rows.filter((row) => row.slug && String(row.slug).trim() !== "");
  });
}
