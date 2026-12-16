import { parse } from "csv-parse/sync";

export default function (eleventyConfig) {
  eleventyConfig.addDataExtension("csv", (contents) => {
    return parse(contents, {
      columns: true,
      skip_empty_lines: true,
      trim: true
    });
  });
}
