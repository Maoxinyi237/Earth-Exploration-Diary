import { useEffect, useRef } from "react";

type Props = { ws: WebSocket | null };

export default function GlobeStream({ ws }: Props) {
  const imgRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    if (!ws) return;

    const onMsg = (evt: MessageEvent) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg?.type === "frame" && msg?.b64 && imgRef.current) {
          imgRef.current.src = `data:image/jpeg;base64,${msg.b64}`;
        }
      } catch {}
    };

    ws.addEventListener("message", onMsg);
    return () => ws.removeEventListener("message", onMsg);
  }, [ws]);

  return (
    <img
      ref={imgRef}
      alt="globe"
      style={{
        width: "100%",
        height: "100%",
        objectFit: "contain",
        display: "block",
        background: "#000",
      }}
    />
  );
}
