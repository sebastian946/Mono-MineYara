// Side-effect CSS imports (src/global.css, used by the web build). Expo writes the same
// declaration into expo-env.d.ts when `expo start` runs, but that file is not committed, so a
// fresh checkout (CI) needs this one to typecheck.
declare module '*.css';
