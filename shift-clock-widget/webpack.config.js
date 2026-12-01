// Same build chain as the other SDK widgets (babel + webpack), minus React and the dev harness.
const path = require("path");

module.exports = {
  mode: "production",
  entry: { "farazhussain.shift-clock-widget": "./src/index.ts" },
  module: {
    rules: [{ test: /\.tsx?$/, use: ["babel-loader"], exclude: /node_modules/ }],
  },
  resolve: {
    extensions: [".ts", ".js"],
    alias: { "widget-sdk": path.resolve(__dirname, "node_modules/@staffbase/widget-sdk") },
  },
  output: { filename: "[name].js", path: path.resolve(__dirname, "dist") },
  performance: { hints: false },
};
