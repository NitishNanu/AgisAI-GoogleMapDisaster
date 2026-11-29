import React, { useState, useRef, useEffect } from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent, act } from "@testing-library/react";
import ReplayScrubberPanel from "../components/Simulation/ReplayScrubberPanel";
import simulationService from "../services/simulationService";
import wsManager from "../services/websocketManager";

const mockUser = { role: "COMMANDER" };

vi.mock("../context/AuthContext", () => ({
    useAuth: () => ({
        user: mockUser,
        token: "mock-jwt-token",
        hasRole: (roles) => roles.includes(mockUser.role),
        isAuthenticated: true,
    }),
}));

vi.mock("../services/simulationService", () => ({
    default: {
        getReplayHistory: vi.fn(),
        getCheckpoints: vi.fn(),
        seekReplayTick: vi.fn(),
        createCheckpoint: vi.fn(),
    },
}));

describe("ReplayScrubberPanel Component", () => {
    const sampleHistory = [
        {
            tick: 1,
            timestamp: "2026-11-27T10:00:00Z",
            safe_citizens: 50,
            endangered_citizens: 5,
            injured_citizens: 2,
            damaged_buildings: 1,
            active_incidents: 1,
            summary: { safe_citizens: 50, damaged_buildings: 1, active_incidents: 1 },
        },
        {
            tick: 5,
            timestamp: "2026-11-27T10:05:00Z",
            safe_citizens: 45,
            endangered_citizens: 8,
            injured_citizens: 4,
            damaged_buildings: 3,
            active_incidents: 2,
            summary: { safe_citizens: 45, damaged_buildings: 3, active_incidents: 2 },
        },
        {
            tick: 10,
            timestamp: "2026-11-27T10:10:00Z",
            safe_citizens: 40,
            endangered_citizens: 12,
            injured_citizens: 6,
            damaged_buildings: 5,
            active_incidents: 3,
            summary: { safe_citizens: 40, damaged_buildings: 5, active_incidents: 3 },
        },
    ];

    const sampleCheckpoints = [
        { name: "Initial Flood Surge", tick: 5, timestamp: "2026-11-27T10:05:00Z" },
    ];

    beforeEach(() => {
        vi.clearAllMocks();
        mockUser.role = "COMMANDER";
        simulationService.getReplayHistory.mockResolvedValue(sampleHistory);
        simulationService.getCheckpoints.mockResolvedValue(sampleCheckpoints);
    });

    it("role CITIZEN: cannot access replay scrubber (shows clearance warning)", async () => {
        mockUser.role = "CITIZEN";

        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        expect(screen.getByTestId("replay-locked-notice")).toBeInTheDocument();
        expect(screen.getByText(/Clearance Required/i)).toBeInTheDocument();
        expect(screen.queryByTestId("replay-slider")).not.toBeInTheDocument();
    });

    it("role COMMANDER: renders scrubber panel with slider, play, and step controls", async () => {
        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => {
            expect(screen.getByTestId("replay-scrubber-panel")).toBeInTheDocument();
            expect(screen.getByTestId("replay-slider")).toBeInTheDocument();
            expect(screen.getByTestId("replay-play-pause")).toBeInTheDocument();
            expect(screen.getByTestId("replay-step-back")).toBeInTheDocument();
            expect(screen.getByTestId("replay-step-forward")).toBeInTheDocument();
        });
    });

    it("scrubbing renders the right snapshot", async () => {
        const onSelectMock = vi.fn();
        const mockSnapshot = {
            tick: 5,
            timestamp: "2026-11-27T10:05:00Z",
            safe_citizens: 45,
            endangered_citizens: 8,
            injured_citizens: 4,
            damaged_buildings: 3,
            active_incidents: 2,
            evacuating_citizens: 11,
            state_snapshot: { tick_count: 5, safe_citizens: 45 },
        };
        simulationService.seekReplayTick.mockResolvedValueOnce(mockSnapshot);

        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={onSelectMock}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => {
            expect(screen.getByTestId("replay-slider")).toBeInTheDocument();
        });

        const slider = screen.getByTestId("replay-slider");
        fireEvent.change(slider, { target: { value: "5" } });

        await waitFor(() => {
            expect(simulationService.seekReplayTick).toHaveBeenCalledWith(5);
            expect(onSelectMock).toHaveBeenCalledWith(mockSnapshot);
            expect(screen.getByTestId("replay-kpi-summary")).toBeInTheDocument();
            expect(screen.getByText("45")).toBeInTheDocument();
            expect(screen.getByText("8")).toBeInTheDocument();
            expect(screen.getByText("4")).toBeInTheDocument();
        });
    });

    it("snapshot caching prevents duplicate API calls for previously fetched ticks", async () => {
        const mockSnapshot5 = {
            tick: 5,
            timestamp: "2026-11-27T10:05:00Z",
            safe_citizens: 45,
            endangered_citizens: 8,
            injured_citizens: 4,
            damaged_buildings: 3,
            active_incidents: 2,
        };
        const mockSnapshot1 = {
            tick: 1,
            timestamp: "2026-11-27T10:00:00Z",
            safe_citizens: 50,
            endangered_citizens: 5,
            injured_citizens: 2,
            damaged_buildings: 1,
            active_incidents: 1,
        };

        simulationService.seekReplayTick.mockResolvedValueOnce(mockSnapshot5);
        simulationService.seekReplayTick.mockResolvedValueOnce(mockSnapshot1);

        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => screen.getByTestId("replay-slider"));
        const slider = screen.getByTestId("replay-slider");

        // First seek to tick 5
        fireEvent.change(slider, { target: { value: "5" } });
        await waitFor(() => expect(simulationService.seekReplayTick).toHaveBeenCalledWith(5));

        // Seek to tick 1
        fireEvent.change(slider, { target: { value: "1" } });
        await waitFor(() => expect(simulationService.seekReplayTick).toHaveBeenCalledWith(1));

        expect(simulationService.seekReplayTick).toHaveBeenCalledTimes(2);

        // Scrub back to tick 5 — should be served from memory cache, NO new API call!
        fireEvent.change(slider, { target: { value: "5" } });
        await waitFor(() => {
            expect(screen.getByText("45")).toBeInTheDocument();
        });
        expect(simulationService.seekReplayTick).toHaveBeenCalledTimes(2);
    });

    it("caps snapshot cache with LRU eviction when capacity is reached", async () => {
        const snap1 = { tick: 1, safe_citizens: 50, endangered_citizens: 5, injured_citizens: 2 };
        const snap2 = { tick: 2, safe_citizens: 48, endangered_citizens: 6, injured_citizens: 3 };
        const snap3 = { tick: 3, safe_citizens: 46, endangered_citizens: 7, injured_citizens: 4 };

        simulationService.seekReplayTick.mockImplementation((t) => {
            if (t === 1) return Promise.resolve(snap1);
            if (t === 2) return Promise.resolve(snap2);
            if (t === 3) return Promise.resolve(snap3);
            return Promise.reject(new Error("Unknown tick"));
        });

        // Set maxCacheEntries to 2
        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                maxCacheEntries={2}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => screen.getByTestId("replay-slider"));
        const slider = screen.getByTestId("replay-slider");

        // Seek tick 1 (cache: [1])
        fireEvent.change(slider, { target: { value: "1" } });
        await waitFor(() => expect(simulationService.seekReplayTick).toHaveBeenCalledWith(1));

        // Seek tick 2 (cache: [1, 2])
        fireEvent.change(slider, { target: { value: "2" } });
        await waitFor(() => expect(simulationService.seekReplayTick).toHaveBeenCalledWith(2));

        // Seek tick 3 (capacity 2 exceeded -> evicts oldest key 1, cache: [2, 3])
        fireEvent.change(slider, { target: { value: "3" } });
        await waitFor(() => expect(simulationService.seekReplayTick).toHaveBeenCalledWith(3));

        expect(simulationService.seekReplayTick).toHaveBeenCalledTimes(3);

        // Seek tick 2 again -> should hit cache!
        fireEvent.change(slider, { target: { value: "2" } });
        await waitFor(() => expect(screen.getByText("48")).toBeInTheDocument());
        expect(simulationService.seekReplayTick).toHaveBeenCalledTimes(3);

        // Seek tick 1 again -> was evicted by LRU, so MUST call API again
        fireEvent.change(slider, { target: { value: "1" } });
        await waitFor(() => expect(simulationService.seekReplayTick).toHaveBeenCalledTimes(4));
        expect(screen.getByText("50")).toBeInTheDocument();
    });

    it("renders slider min and max in ascending chronological order from history", async () => {
        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );
        await waitFor(() => screen.getByTestId("replay-slider"));
        const slider = screen.getByTestId("replay-slider");
        expect(Number(slider.min)).toBe(1);
        expect(Number(slider.max)).toBe(10);
        expect(Number(slider.min)).toBeLessThan(Number(slider.max));
    });

    it("error state displays on out-of-range or missing tick (404)", async () => {
        simulationService.seekReplayTick.mockRejectedValueOnce({
            response: {
                data: {
                    detail: "No replay snapshot found for tick 5. Available tick range: [1, 50].",
                },
            },
        });

        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => screen.getByTestId("replay-slider"));
        const slider = screen.getByTestId("replay-slider");

        fireEvent.change(slider, { target: { value: "5" } });

        await waitFor(() => {
            expect(screen.getByTestId("replay-error")).toBeInTheDocument();
            expect(
                screen.getByText("No replay snapshot found for tick 5. Available tick range: [1, 50].")
            ).toBeInTheDocument();
        });
    });

    it("live websocket updates are ignored during replay and resume on 'Return to live'", async () => {
        function DashboardLiveReplayIntegration() {
            const [isReplayMode, setIsReplayMode] = useState(false);
            const [cityState, setCityState] = useState({ tick_count: 5, safe_citizens: 50 });
            const isReplayModeRef = useRef(isReplayMode);

            useEffect(() => {
                isReplayModeRef.current = isReplayMode;
            }, [isReplayMode]);

            useEffect(() => {
                const unsub = wsManager.subscribe("SIMULATION_TICK", (tickData) => {
                    if (isReplayModeRef.current) {
                        return; // Ignored during replay!
                    }
                    setCityState({ tick_count: tickData.tick, safe_citizens: tickData.safe_citizens });
                });
                return unsub;
            }, []);

            const handleSelectSnapshot = (snapshot) => {
                setIsReplayMode(true);
                isReplayModeRef.current = true;
                setCityState({ tick_count: snapshot.tick, safe_citizens: snapshot.safe_citizens });
            };

            const handleReturnToLive = () => {
                setIsReplayMode(false);
                isReplayModeRef.current = false;
                setCityState({ tick_count: 10, safe_citizens: 40 }); // Live restored
            };

            return (
                <div>
                    <div data-testid="dashboard-tick">{cityState.tick_count}</div>
                    <div data-testid="dashboard-safe">{cityState.safe_citizens}</div>
                    <ReplayScrubberPanel
                        currentTick={10}
                        isReplayMode={isReplayMode}
                        onSelectSnapshot={handleSelectSnapshot}
                        onReturnToLive={handleReturnToLive}
                    />
                </div>
            );
        }

        const mockSnap = {
            tick: 2,
            safe_citizens: 45,
            endangered_citizens: 5,
            injured_citizens: 2,
        };
        simulationService.seekReplayTick.mockResolvedValueOnce(mockSnap);

        render(<DashboardLiveReplayIntegration />);

        await waitFor(() => screen.getByTestId("replay-slider"));
        expect(screen.getByTestId("dashboard-tick")).toHaveTextContent("5");

        // 1. Live WS tick received while not in replay -> updates state
        act(() => {
            wsManager.handleIncomingMessage({
                event: "SIMULATION_TICK",
                data: { tick: 6, safe_citizens: 49 },
            });
        });
        expect(screen.getByTestId("dashboard-tick")).toHaveTextContent("6");

        // 2. User scrubs to tick 2 -> enters Replay Mode
        const slider = screen.getByTestId("replay-slider");
        fireEvent.change(slider, { target: { value: "2" } });
        await waitFor(() => {
            expect(screen.getByTestId("dashboard-tick")).toHaveTextContent("2");
            expect(screen.getByTestId("dashboard-safe")).toHaveTextContent("45");
        });

        // 3. Live WS tick received while IN REPLAY -> MUST BE IGNORED!
        act(() => {
            wsManager.handleIncomingMessage({
                event: "SIMULATION_TICK",
                data: { tick: 7, safe_citizens: 35 },
            });
        });
        expect(screen.getByTestId("dashboard-tick")).toHaveTextContent("2");
        expect(screen.getByTestId("dashboard-safe")).toHaveTextContent("45");

        // 4. Click Return to live -> restores live state
        const returnBtn = screen.getByTestId("return-to-live-btn");
        fireEvent.click(returnBtn);
        expect(screen.getByTestId("dashboard-tick")).toHaveTextContent("10");
        expect(screen.getByTestId("dashboard-safe")).toHaveTextContent("40");

        // 5. Subsequent live WS tick received -> updates live state again!
        act(() => {
            wsManager.handleIncomingMessage({
                event: "SIMULATION_TICK",
                data: { tick: 11, safe_citizens: 38 },
            });
        });
        expect(screen.getByTestId("dashboard-tick")).toHaveTextContent("11");
        expect(screen.getByTestId("dashboard-safe")).toHaveTextContent("38");
    });

    it("shows REPLAY - not live banner in replay mode and calls onReturnToLive when clicked", async () => {
        const onReturnMock = vi.fn();

        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={true}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={onReturnMock}
            />
        );

        await waitFor(() => {
            expect(screen.getByTestId("replay-active-banner")).toBeInTheDocument();
            expect(screen.getByText(/REPLAY — not live/i)).toBeInTheDocument();
        });

        const returnBtn = screen.getByTestId("return-to-live-btn");
        fireEvent.click(returnBtn);

        expect(onReturnMock).toHaveBeenCalledTimes(1);
    });

    it("toggles play/pause playback and updates speed multipliers", async () => {
        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => screen.getByTestId("replay-play-pause"));
        const playBtn = screen.getByTestId("replay-play-pause");
        expect(playBtn).toHaveTextContent("▶ Play");

        fireEvent.click(playBtn);
        expect(playBtn).toHaveTextContent("⏸ Pause");

        // Speed multipliers
        const speed2x = screen.getByTestId("speed-2x");
        fireEvent.click(speed2x);
        expect(speed2x).toHaveClass("active");

        fireEvent.click(playBtn);
        expect(playBtn).toHaveTextContent("▶ Play");
    });

    it("renders checkpoint pins and jumps to checkpoint tick on click", async () => {
        const mockSnapshot5 = {
            tick: 5,
            timestamp: "2026-11-27T10:05:00Z",
            safe_citizens: 45,
            endangered_citizens: 8,
            injured_citizens: 4,
            damaged_buildings: 3,
            active_incidents: 2,
        };
        simulationService.seekReplayTick.mockResolvedValueOnce(mockSnapshot5);

        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => {
            expect(screen.getByTestId("checkpoint-pin-Initial Flood Surge")).toBeInTheDocument();
            expect(screen.getByTestId("checkpoint-chip-Initial Flood Surge")).toBeInTheDocument();
        });

        const pin = screen.getByTestId("checkpoint-pin-Initial Flood Surge");
        fireEvent.click(pin);

        await waitFor(() => {
            expect(simulationService.seekReplayTick).toHaveBeenCalledWith(5);
        });
    });

    it("creates a new named checkpoint via input and save button", async () => {
        simulationService.createCheckpoint.mockResolvedValueOnce({
            name: "Evacuation Complete",
            tick: 10,
        });

        render(
            <ReplayScrubberPanel
                currentTick={10}
                isReplayMode={false}
                onSelectSnapshot={vi.fn()}
                onReturnToLive={vi.fn()}
            />
        );

        await waitFor(() => screen.getByTestId("checkpoint-name-input"));
        const input = screen.getByTestId("checkpoint-name-input");
        const saveBtn = screen.getByTestId("checkpoint-save-btn");

        fireEvent.change(input, { target: { value: "Evacuation Complete" } });
        fireEvent.click(saveBtn);

        await waitFor(() => {
            expect(simulationService.createCheckpoint).toHaveBeenCalledWith("Evacuation Complete");
        });
    });
});
