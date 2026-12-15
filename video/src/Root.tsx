import React from "react";
import { Composition } from "remotion";
import { Dossier, SECTIONS, FPS } from "./Dossier";

const total = SECTIONS.reduce((a, s) => a + s.sec, 0) * FPS;
export const Root: React.FC = () => (
  <Composition id="Dossier" component={Dossier} durationInFrames={total} fps={FPS} width={1920} height={1080}
    defaultProps={{ voice: "" as string }} />
);
