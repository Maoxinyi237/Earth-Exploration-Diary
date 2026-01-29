import { useEffect, useRef, useState } from "react";
import { Hands } from "@mediapipe/hands";
import { Camera } from "@mediapipe/camera_utils";

const MIRROR_VIDEO = true;

type Props = { ws: WebSocket | null };

function dist(a: any, b: any) {
  const dx = a.x - b.x;
  const dy = a.y - b.y;
  return Math.sqrt(dx * dx + dy * dy);
}

function fingerExtended(lm: any[], tipIdx: number, pipIdx: number) {
  const wrist = lm[0];
  const tip = lm[tipIdx];
  const pip = lm[pipIdx];

  // 放宽一点：1.02 比你之前的 1.05 更容易判为伸直
  return dist(tip, wrist) > dist(pip, wrist) * 1.02;
}

function isOpenPalm(lm: any[]) {
  const index = fingerExtended(lm, 8, 6);
  const middle = fingerExtended(lm, 12, 10);
  const ring = fingerExtended(lm, 16, 14);
  const pinky = fingerExtended(lm, 20, 18);
  const count = [index, middle, ring, pinky].filter(Boolean).length;
  return count >= 3; // 张开
}

// ✅ 更宽松、更符合“食指模式”
function isIndexPoint(lm: any[]) {
  const index = fingerExtended(lm, 8, 6);
  const middle = fingerExtended(lm, 12, 10);
  const ring = fingerExtended(lm, 16, 14);
  const pinky = fingerExtended(lm, 20, 18);

  // 食指必须伸
  if (!index) return false;

  // 其他三指最多允许 1 根被误判为伸直（现实里很常见）
  const othersExtended = [middle, ring, pinky].filter(Boolean).length;
  if (othersExtended > 1) return false;

  // 避免和 openPalm 抢模式：如果已经算 openPalm，就不要当 indexPoint
  if (isOpenPalm(lm)) return false;

  return true;
}


function toScreenXY(x: number, y: number) {
  return { sx: x * window.innerWidth, sy: y * window.innerHeight };
}

export default function HandController({ ws }: Props) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [status, setStatus] = useState("init...");

  // rotate
  const lastPalmX = useRef<number | null>(null);
  const lastPalmY = useRef<number | null>(null);

  // crosshair
  const [cross, setCross] = useState<{ x: number; y: number } | null>(null);

  // dwell-in-area click
  const anchor = useRef<{ x: number; y: number } | null>(null);
  const dwellStart = useRef<number | null>(null);
  const clickedCooldown = useRef(false);

  useEffect(() => {
    const videoEl = videoRef.current;
    if (!videoEl) return;

    setStatus("starting mediapipe...");

    const hands = new Hands({
      locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`,
    });

    hands.setOptions({
      maxNumHands: 1,
      modelComplexity: 1,
      minDetectionConfidence: 0.6,
      minTrackingConfidence: 0.6,
    });

    hands.onResults((results: any) => {
      const lm = results?.multiHandLandmarks?.[0];
      if (!lm) {
        setStatus("no hand");
        lastPalmX.current = null;
        lastPalmY.current = null;
        setCross(null);
        anchor.current = null;
        dwellStart.current = null;
        clickedCooldown.current = false;
        return;
      }

      if (!ws) {
        setStatus("hand ✅ (ws null)");
        return;
      }
      if (ws.readyState !== WebSocket.OPEN) {
        setStatus(`hand ✅ (ws not open: ${ws.readyState})`);
        return;
      }

      const openPalm = isOpenPalm(lm);
      const indexPoint = isIndexPoint(lm);

      // =========================
      // POINT MODE: crosshair + dwell click in small area
      // =========================
      if (indexPoint) {
        setStatus("POINT MODE ✅");

        const tip = lm[8];

        // ✅ 关键：视频镜像了，准星也必须镜像同一套坐标
         const nx = MIRROR_VIDEO ? (1 - tip.x) : tip.x;
         const ny = tip.y;

        const { sx, sy } = toScreenXY(nx, ny);
        setCross({ x: sx, y: sy });

        const now = performance.now();

        // ✅ 允许的“稳定范围半径”(像素)
        const RADIUS_PX = 18; // 你想更容易触发就调大 22~28
        // ✅ 需要停留的时间
        const DWELL_MS = 450;

        if (anchor.current == null) {
          anchor.current = { x: sx, y: sy };
          dwellStart.current = now;
          clickedCooldown.current = false;
          return;
        }

        const ax = anchor.current.x;
        const ay = anchor.current.y;
        const d = Math.hypot(sx - ax, sy - ay);

        if (d <= RADIUS_PX) {
          // 仍在稳定范围内：累计时间
          if (dwellStart.current == null) dwellStart.current = now;

          const elapsed = now - dwellStart.current;

          if (elapsed >= DWELL_MS && !clickedCooldown.current) {
            clickedCooldown.current = true;

            const payload = {
              type: "enter_album",
              country: "China", // 先占位，后续做真实国家拾取
              screenX: sx,
              screenY: sy,
              screenW: window.innerWidth,
              screenH: window.innerHeight,
            };

            console.log("[hand] DWELL-IN-AREA CLICK ->", payload);
            ws.send(JSON.stringify(payload));
          }
        } else {
          // 超出稳定范围：重置锚点与计时
          anchor.current = { x: sx, y: sy };
          dwellStart.current = now;
          clickedCooldown.current = false;
        }

        // 指向模式不旋转
        lastPalmX.current = null;
        lastPalmY.current = null;
        return;
      }

      // 非指向模式：清理准星与 dwell 状态
      setCross(null);
      anchor.current = null;
      dwellStart.current = null;
      clickedCooldown.current = false;

      // =========================
      // ROTATE MODE: open palm -> rotate (more sensitive)
      // =========================
      if (openPalm) {
        setStatus("ROTATE MODE ✅ (open palm)");

        const palmX = (lm[0].x + lm[9].x) * 0.5;
        const palmY = (lm[0].y + lm[9].y) * 0.5;

        if (lastPalmX.current == null || lastPalmY.current == null) {
          lastPalmX.current = palmX;
          lastPalmY.current = palmY;
          return;
        }

        const dx = palmX - lastPalmX.current;
        const dy = palmY - lastPalmY.current;

        lastPalmX.current = palmX;
        lastPalmY.current = palmY;

        const ROT_GAIN = 420;

        // ✅ 左右修正：取反
        const dyaw = -dx * 220;  // 取反


        // 上下通常是对的，如果你觉得上下也反，再把 dpitch 改成 +dy * ROT_GAIN
        const dpitch = -dy * ROT_GAIN;

        // 更小死区
        if (Math.abs(dyaw) < 0.05 && Math.abs(dpitch) < 0.05) return;

        ws.send(JSON.stringify({ type: "rotate", dyaw, dpitch }));
        return;
      }

      setStatus("hand ✅ (idle)");
      lastPalmX.current = null;
      lastPalmY.current = null;
    });

    const cam = new Camera(videoEl, {
      onFrame: async () => {
        await hands.send({ image: videoEl });
      },
      width: 640,
      height: 480,
    });

    cam
      .start()
      .then(() => setStatus("camera started ✅"))
      .catch((e) => {
        console.error(e);
        setStatus("camera failed ❌ (check permission)");
      });

    return () => {
      cam.stop();
      hands.close();
    };
  }, [ws]);

  return (
    <>
      <div style={{ position: "fixed", left: 12, bottom: 12, color: "#0f0", zIndex: 999999 }}>
        {status}
      </div>

      <video
          ref={videoRef}
          style={{
            position: "fixed",
            right: 12,
            bottom: 12,
            width: 240,
            height: 180,
            zIndex: 9999,
            border: "1px solid #444",
            borderRadius: 8,

    // ✅ 关键：修正“现实 vs 视频”方向相反
          transform: "scaleX(-1)",
      }}
          playsInline
           muted
      />


      {cross && (
        <div
          style={{
            position: "fixed",
            left: 0,
            top: 0,
            width: "100vw",
            height: "100vh",
            pointerEvents: "none",
            zIndex: 999998,
          }}
        >
          <div
            style={{
              position: "absolute",
              left: 0,
              top: cross.y,
              width: "100%",
              height: 1,
              background: "rgba(255,255,0,0.85)",
              boxShadow: "0 0 10px rgba(255,255,0,0.6)",
            }}
          />
          <div
            style={{
              position: "absolute",
              left: cross.x,
              top: 0,
              width: 1,
              height: "100%",
              background: "rgba(255,255,0,0.85)",
              boxShadow: "0 0 10px rgba(255,255,0,0.6)",
            }}
          />
          <div
            style={{
              position: "absolute",
              left: cross.x - 4,
              top: cross.y - 4,
              width: 8,
              height: 8,
              borderRadius: 999,
              background: "rgba(255,255,0,0.95)",
              boxShadow: "0 0 14px rgba(255,255,0,0.8)",
            }}
          />
        </div>
      )}
    </>
  );
}
