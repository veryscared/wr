import { parse } from "csv-parse/sync";

export default function (eleventyConfig) {
  eleventyConfig.addDataExtension("csv", (contents) => {
    const rows = parse(contents, {
      columns: true,
      skip_empty_lines: true,
      trim: true
    });
    return rows.filter((row) => row.slug && row.slug.trim() !== "");
  });
}
