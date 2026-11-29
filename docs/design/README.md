# Design references

`runner-reference.html` is the v2 timed runner design that won the Nov 28, 2026 bake-off (Claude Fable 5.2; see
`docs/V2.md` "Model routing"). It is a self-contained prototype: open it in a browser, use the keyboard (`?` lists keys,
`5` and `9` preview the 5-minute alert and the 90-second nudge). W2 ports it to React against the `/api/timed` contract,
and W4 carries its language to the other screens. It is a reference, not shipped code.
