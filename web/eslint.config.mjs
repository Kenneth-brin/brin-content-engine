import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Components copied from React Bits (reactbits.dev), kept close to upstream so they can be
  // updated. They keep the latest props in refs during render, which the React Compiler rules
  // flag; this app does not use the React Compiler, so the pattern is safe here. Our own code
  // keeps every rule.
  {
    files: [
      "src/components/{BranchedMenu,ClickSpark,Magnet,Counter,DotGrid,FuseButton,MagicBento,RubberSegment}.tsx",
    ],
    rules: {
      "react-hooks/refs": "off",
      "react-hooks/purity": "off",
      "react-hooks/use-memo": "off",
      "react-hooks/set-state-in-effect": "off",
      "@next/next/no-img-element": "off",
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
