import { useEffect, useState } from "react";
import GlobeStream from "./components/GlobeStream";
import HandController from "./components/HandController";
import AlbumModal from "./components/AlbumModal";

export default function App() {
  const [ws, setWs] = useState<WebSocket | null>(null);

  // ✅ 新增：相册弹窗状态（必须写在组件函数里）
  const [albumOpen, setAlbumOpen] = useState(false);
  const [albumCountry, setAlbumCountry] = useState<string | null>(null);
  const [albumMsg, setAlbumMsg] = useState<string>("");
  const [albumMode, setAlbumMode] = useState<"photo" | "summary" | "view">("photo");

  useEffect(() => {
    const socket = new WebSocket("ws://127.0.0.1:8000/ws");

    socket.onopen = () => console.log("[app] WS open ✅");
    socket.onerror = (e) => console.error("[app] WS error", e);
    socket.onclose = () => console.log("[app] WS closed");

    // ✅ 关键：接收后端消息（frame / open_album）
    socket.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);

        // frame 由 GlobeStream 自己处理即可（你那边一般是 GlobeStream 内部监听）
        // 但如果 GlobeStream 依赖 App 转发，也可以在这里转发——目前先不管 frame

        if (msg?.type === "open_album") {
          const data = msg.data || {};
          console.log("[app] open_album received:", data);

          setAlbumCountry(data.country ?? null);
          setAlbumMsg(data.message ?? "");
          setAlbumOpen(true);
        }
      } catch (e) {
        // 不是 JSON 就忽略
      }
    };

    setWs(socket);

    return () => {
      try {
        socket.close();
      } catch {}
    };
  }, []);

  return (
    <div
      style={{
        width: "100vw",
        height: "100vh",
        background: "#000",
        overflow: "hidden",
        position: "relative",
      }}
    >
      {/* 左上角：相册操作按钮 */}
      <div
        style={{
          position: "absolute",
          top: 16,
          left: 16,
          zIndex: 10,
          display: "flex",
          flexDirection: "column",
          gap: 8,
        }}
      >
        <button
          style={{
            padding: "10px 18px",
            borderRadius: 12,
            border: "1px solid rgba(160,220,255,0.35)",
            background: "rgba(5,20,40,0.85)",
            color: "#d6f2ff",
            cursor: "pointer",
            fontSize: 14,
          }}
          onClick={() => {
            // 手动上传：不依赖地球选择国家，在弹窗内选择
            setAlbumCountry(null);
            setAlbumMsg("");
            setAlbumMode("photo");
            setAlbumOpen(true);
          }}
        >
          Upload photo
        </button>

        <button
          style={{
            padding: "10px 18px",
            borderRadius: 12,
            border: "1px solid rgba(160,220,255,0.35)",
            background: "rgba(5,20,40,0.85)",
            color: "#d6f2ff",
            cursor: "pointer",
            fontSize: 14,
          }}
          onClick={() => {
            setAlbumCountry(null);
            setAlbumMsg("");
            setAlbumMode("summary");
            setAlbumOpen(true);
          }}
        >
          Upload sum
        </button>

        <button
          style={{
            padding: "10px 18px",
            borderRadius: 12,
            border: "1px solid rgba(160,220,255,0.35)",
            background: "rgba(5,20,40,0.85)",
            color: "#d6f2ff",
            cursor: "pointer",
            fontSize: 14,
          }}
          onClick={() => {
            setAlbumCountry(null);
            setAlbumMsg("");
            setAlbumMode("view");
            setAlbumOpen(true);
          }}
        >
          View album
        </button>
      </div>

      <GlobeStream ws={ws} />
      <HandController ws={ws} />

      {/* ✅ 空相册弹窗：后端发 open_album 就会弹 */}
      <AlbumModal
        open={albumOpen}
        country={albumCountry}
        message={albumMsg}
        mode={albumMode}
        onClose={() => setAlbumOpen(false)}
      />
    </div>
  );
}
