/**
 * AegisAI Simulation Timeline & Checkpoint Manager
 * Wrapper around ReplayScrubberPanel for timeline scrub, playback and checkpointing.
 */

import React from "react";
import ReplayScrubberPanel from "./ReplayScrubberPanel";

export function SimulationTimeline(props) {
    return <ReplayScrubberPanel {...props} />;
}

export default SimulationTimeline;
