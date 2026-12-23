import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, roomWsUrl, saveSession } from "./api";
import { Navbar } from "./components/Navbar";
import { AuctionRoomPage } from "./pages/AuctionRoomPage";
import { HistoryPage } from "./pages/HistoryPage";
import { LandingPage } from "./pages/LandingPage";
import { LobbyBrowserPage } from "./pages/LobbyBrowserPage";
import { LobbyRoomPage } from "./pages/LobbyRoomPage";
import { LineupPage } from "./pages/LineupPage";
import { ResultsPage } from "./pages/ResultsPage";
import { RetentionsPage } from "./pages/RetentionsPage";
import { SeasonSelectPage } from "./pages/SeasonSelectPage";
import { SquadPage } from "./pages/SquadPage";
import type { AppScreen, RoomState } from "./types";

export const App: React.FC = () => {
  const [screen, setScreen] = useState<AppScreen>("landing");
  const [defaultSeasonYear, setDefaultSeasonYear] = useState<number>(2018);
  const [room, setRoom] = useState<RoomState | null>(null);
  const [sessionToken, setSessionToken] = useState<string>("");
  const [participantId, setParticipantId] = useState<number>(0);
  const [resultsRoomCode, setResultsRoomCode] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState<boolean>(false);

  const wsRef = useRef<WebSocket | null>(null);

  const connectWs = useCallback((code: string, token: string) => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    const ws = new WebSocket(roomWsUrl(code, token));
    wsRef.current = ws;

    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onerror = () => setWsConnected(false);
    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "state" && msg.data) {
          const nextRoom = msg.data as RoomState;
          setRoom(nextRoom);
          if (nextRoom.status === "completed") {
            setResultsRoomCode(nextRoom.room_code);
            setScreen((prev) => (prev === "lobby" || prev === "auction" ? "lineup" : prev));
          }
        }
      } catch {
        // ignore malformed frames
      }
    };
  }, []);

  useEffect(() => {
    return () => {
      wsRef.current?.close();
    };
  }, []);

  // Reconnect heartbeat ping
  useEffect(() => {
    if (!wsConnected) return;
    const id = window.setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "ping" }));
      }
    }, 15000);
    return () => window.clearInterval(id);
  }, [wsConnected]);

  const handleRoomEntered = async (payload: {
    roomCode: string;
    sessionToken: string;
    participantId: number;
    displayName: string;
  }) => {
    saveSession(payload);
    setSessionToken(payload.sessionToken);
    setParticipantId(payload.participantId);
    setResultsRoomCode(payload.roomCode);

    const state = await api.getRoom(payload.roomCode);
    setRoom(state);
    connectWs(payload.roomCode, payload.sessionToken);

    if (state.status === "live" || state.status === "paused") {
      setScreen("auction");
    } else if (state.status === "completed") {
      setScreen("results");
    } else {
      setScreen("lobby");
    }
  };

  const handleCreateRoomForSeason = (year: number) => {
    setDefaultSeasonYear(year);
    setScreen("lobby_browser");
  };

  const handleOpenHistoryResults = (code: string) => {
    setResultsRoomCode(code);
    setScreen("results");
  };

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar
        screen={screen}
        room={room}
        wsConnected={wsConnected}
        onNavigate={(next) => {
          if (next === "results" && room) {
            setResultsRoomCode(room.room_code);
          }
          setScreen(next);
        }}
      />

      <main className="flex-1">
        {screen === "landing" && <LandingPage onNavigate={setScreen} />}

        {screen === "seasons" && (
          <SeasonSelectPage onCreateRoomForSeason={handleCreateRoomForSeason} />
        )}

        {screen === "lobby_browser" && (
          <LobbyBrowserPage
            defaultSeasonYear={defaultSeasonYear}
            onRoomEntered={handleRoomEntered}
          />
        )}

        {screen === "lobby" && room && (
          <LobbyRoomPage
            room={room}
            sessionToken={sessionToken}
            participantId={participantId}
            onRoomUpdated={setRoom}
            onNavigate={setScreen}
          />
        )}

        {screen === "retentions" && room && (
          <RetentionsPage
            room={room}
            sessionToken={sessionToken}
            participantId={participantId}
            onRoomUpdated={setRoom}
            onNavigate={setScreen}
          />
        )}

        {screen === "auction" && room && (
          <AuctionRoomPage
            room={room}
            sessionToken={sessionToken}
            participantId={participantId}
            onRoomUpdated={setRoom}
            onNavigate={(next) => {
              if (next === "results") setResultsRoomCode(room.room_code);
              setScreen(next);
            }}
          />
        )}

        {screen === "squad" && room && (
          <SquadPage room={room} participantId={participantId} onNavigate={setScreen} />
        )}

        {screen === "lineup" && room && (
          <LineupPage
            roomCode={room.room_code}
            sessionToken={sessionToken}
            participantId={participantId}
            onNavigate={(next) => {
              if (next === "results") setResultsRoomCode(room.room_code);
              setScreen(next);
            }}
          />
        )}

        {screen === "results" && (resultsRoomCode || room?.room_code) && (
          <ResultsPage
            roomCode={(resultsRoomCode || room?.room_code)!}
            onOpenLineup={room ? () => setScreen("lineup") : undefined}
          />
        )}

        {screen === "history" && (
          <HistoryPage onOpenResults={handleOpenHistoryResults} />
        )}
      </main>

      <footer className="border-t border-slate-800/70 py-4 text-center text-[11px] text-slate-500">
        IPL Historical Auction Simulator MVP • Verified season stats only • Missing data explicitly flagged
      </footer>
    </div>
  );
};

export default App;
