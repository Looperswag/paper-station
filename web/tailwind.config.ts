import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // 牛皮纸色阶
        kraft: {
          50: "#f7efda",
          100: "#f1e7cf",
          200: "#e7d8b0",
          300: "#d8c193",
          400: "#c9ad78",
          500: "#b8975c",
          600: "#9c7d46",
          700: "#7a6038",
          800: "#5c4a2e",
          900: "#3a2f1b",
        },
        ink: "#2b2417", // 打字机墨色
        sepia: "#5c4a2e",
        stamp: "#9b3a2b", // 红印章
        foxing: "#8a6d3b", // 霉斑/做旧斑点
      },
      fontFamily: {
        // 拉丁字形用打字机体，中文字形按 per-glyph 回退到宋体
        typewriter: [
          "var(--font-typewriter)",
          '"Courier New"',
          '"Songti SC"',
          "STSong",
          '"Noto Serif SC"',
          "monospace",
        ],
        stamp: ["var(--font-stamp)", '"Songti SC"', "Georgia", "serif"],
        zh: ['"Songti SC"', "STSong", '"Noto Serif SC"', "serif"],
      },
      boxShadow: {
        // 双线边框（两道内描边）+ 纸张投影
        frame:
          "0 0 0 1px #6b5a3e, 0 0 0 4px #f1e7cf, 0 0 0 5px #6b5a3e, 0 6px 22px rgba(50,38,18,0.35)",
        sheet: "0 2px 10px rgba(50,38,18,0.28)",
      },
    },
  },
  plugins: [],
};

export default config;
