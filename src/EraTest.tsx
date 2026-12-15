import React from "react";
import { MapScene } from "./scenes/MapScene";

/** Tiny test scene for the historical-borders layer (npx remotion still EraTest --props='{"era":1600,"realm":"Mughal Empire"}' --frame=70). */
export const EraTest: React.FC<any> = (p) => (
  <MapScene idx="t" duration={4} focus={p.focus ?? ["India"]} highlight={p.highlight ?? p.focus ?? ["India"]} margin={0.25}
    label={p.label ?? "TEST"} date={p.date} era={p.era} realm={p.realm} />
);
