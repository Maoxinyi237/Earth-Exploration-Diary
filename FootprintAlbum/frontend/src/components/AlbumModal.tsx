import { useEffect, useState } from "react";

type Props = {
  open: boolean;
  country: string | null;
  message?: string;
  // mode = "photo": 普通图文；"summary": 日志/随笔，可无图；"view": 只查看
  mode?: "photo" | "summary" | "view";
  onClose: () => void;
};

type Photo = {
  id: string;
  album_key: string;
  original_filename: string;
  mime: string;
  file_size: number;
  uploaded_at: string;
  shot_time: string | null;
  gps_lat: number | null;
  gps_lon: number | null;
  caption: string;
  raw_url: string;
};

export default function AlbumModal({
  open,
  country,
  message,
  mode = "photo",
  onClose,
}: Props) {
  // 如果是从地球点击进来的，用后端给的国家；否则允许在弹窗里手动选择国家
  const [manualAlbumKey, setManualAlbumKey] = useState<string>("default");
  const [countryOpen, setCountryOpen] = useState(false);
  const albumKey = country ?? manualAlbumKey;
  const countryOptions = [
    { value: "default", label: "选择国家" },
    { value: "China", label: "China" },
    { value: "Japan", label: "Japan" },
    { value: "South Korea", label: "South Korea" },
    { value: "Thailand", label: "Thailand" },
    { value: "Vietnam", label: "Vietnam" },
    { value: "Malaysia", label: "Malaysia" },
    { value: "Philippines", label: "Philippines" },
    { value: "Indonesia", label: "Indonesia" },
    { value: "Singapore", label: "Singapore" },
  ];
  const currentAlbumLabel =
    country ?? countryOptions.find((c) => c.value === albumKey)?.label ?? "选择国家";
  const apiBase = "http://127.0.0.1:8000";

  const [photos, setPhotos] = useState<Photo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [caption, setCaption] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(
        `${apiBase}/photos?album_key=${encodeURIComponent(albumKey)}&limit=50`,
      );
      if (!res.ok) throw new Error(`list failed: ${res.status}`);
      const data = (await res.json()) as Photo[];
      setPhotos(data);
    } catch (e) {
      setError((e as Error)?.message ?? String(e));
    } finally {
      // 刷新同时重置当前编辑状态
      setCaption("");
      setFile(null);
      setFileInputKey((k) => k + 1);
      setLoading(false);
    }
  }

  async function upload() {
    if (mode === "view") return;
    // 图文模式必须有图；总结模式允许“只有文字”
    if (mode === "photo" && !file) return;
    if (mode === "summary" && !file && !caption.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("album_key", albumKey);
      fd.append("caption", caption);
      if (file) {
        fd.append("file", file);
      }

      const res = await fetch(`${apiBase}/photos`, {
        method: "POST",
        body: fd,
      });
      if (!res.ok) throw new Error(`upload failed: ${res.status}`);
      setCaption("");
      setFile(null);
      setFileInputKey((k) => k + 1);
      await refresh();
    } catch (e) {
      setError((e as Error)?.message ?? String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!open) {
      // 关闭时清理状态
      setPhotos([]);
      setCaption("");
      setFile(null);
      setFileInputKey((k) => k + 1);
      setError(null);
       setCountryOpen(false);
      // 非地球入口时，下次默认回到 default，避免残留选择
      if (!country) {
        setManualAlbumKey("default");
      }
      return;
    }
    if (albumKey !== "default") {
      // 只有选了有效国家才加载
      refresh();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, albumKey, country]);

  if (!open) return null;

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0,0,0,0.55)",
        zIndex: 99999,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: "min(920px, 94vw)",
          height: "min(620px, 82vh)",
          background: "#0b0f14",
          border: "1px solid rgba(160,220,255,0.45)",
          borderRadius: 16,
          boxShadow: "0 18px 50px rgba(0,0,0,0.75)",
          padding: 18,
          color: "#d6f2ff",
          display: "flex",
          flexDirection: "column",
          gap: 12,
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <div style={{ fontSize: 18, fontWeight: 700 }}>
            {albumKey !== "default"
              ? `${albumKey} - Album`
              : country
                ? `${country} - Album`
                : "Album"}
          </div>

          <button
            onClick={onClose}
            style={{
              background: "transparent",
              border: "1px solid rgba(160,220,255,0.25)",
              color: "#d6f2ff",
              borderRadius: 10,
              padding: "6px 10px",
              cursor: "pointer",
            }}
          >
            Close
          </button>
        </div>

        {message && (
          <div style={{ marginTop: 14, opacity: 0.9 }}>{message}</div>
        )}

        <div
          style={{
            padding: mode === "view" ? 8 : 12,
            border: "1px solid rgba(160,220,255,0.2)",
            borderRadius: 12,
            display: "flex",
            flexDirection: "row",
            gap: 10,
            alignItems: "flex-start",
          }}
        >
          {/* 只有非地球入口时允许手动选择国家 */}
          {!country && (
            <div style={{ position: "relative", minWidth: 170 }}>
              <button
                type="button"
                onClick={() => setCountryOpen((v) => !v)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  background: "rgba(4,10,20,0.96)",
                  border: "1px solid rgba(160,220,255,0.38)",
                  borderRadius: 10,
                  padding: "6px 10px",
                  color: "#e5f5ff",
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  fontSize: 12,
                }}
              >
                <span>{currentAlbumLabel}</span>
                <span style={{ opacity: 0.8 }}>▼</span>
              </button>
              {countryOpen && (
                <div
                  style={{
                    position: "absolute",
                    top: "calc(100% + 4px)",
                    left: 0,
                    right: 0,
                    background: "rgba(4,10,20,0.98)",
                    borderRadius: 10,
                    border: "1px solid rgba(160,220,255,0.4)",
                    boxShadow: "0 12px 30px rgba(0,0,0,0.7)",
                    maxHeight: 260,
                    overflowY: "auto",
                    zIndex: 20,
                  }}
                >
                  {countryOptions.map((opt) => {
                    const selected = opt.value === albumKey;
                    return (
                      <div
                        key={opt.value}
                        onClick={() => {
                          setManualAlbumKey(opt.value || "default");
                          setCountryOpen(false);
                        }}
                        style={{
                          padding: "6px 10px",
                          fontSize: 12,
                          cursor: "pointer",
                          background: selected
                            ? "rgba(27,118,255,0.35)"
                            : "transparent",
                          color: selected ? "#ffffff" : "#e5f5ff",
                        }}
                      >
                        {opt.label}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* 右侧编辑/操作区域 */}
          <div
            style={{
              flex: 1,
              display: "flex",
              flexDirection: "column",
              gap: 8,
            }}
          >
            {mode !== "view" && (
              <div
                style={{
                  display: "flex",
                  gap: 10,
                  alignItems: "flex-start",
                }}
              >
                <input
                  type="file"
                  accept="image/*"
                  key={fileInputKey}
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  style={{ maxWidth: 160 }}
                />

                {mode === "summary" ? (
                  <textarea
                    value={caption}
                    onChange={(e) => setCaption(e.target.value)}
                    placeholder="写点今天的随笔，可以只写文字，也可以附带一张照片"
                    rows={3}
                    style={{
                      flex: 1,
                      resize: "vertical",
                      minHeight: 72,
                      background: "rgba(6,16,30,0.95)",
                      border: "1px solid rgba(160,220,255,0.28)",
                      borderRadius: 10,
                      padding: "8px 10px",
                      color: "#d6f2ff",
                      outline: "none",
                    }}
                  />
                ) : (
                  <input
                    value={caption}
                    onChange={(e) => setCaption(e.target.value)}
                    placeholder="输入文案（caption）"
                    style={{
                      flex: 1,
                      background: "rgba(6,16,30,0.95)",
                      border: "1px solid rgba(160,220,255,0.28)",
                      borderRadius: 10,
                      padding: "8px 10px",
                      color: "#d6f2ff",
                      outline: "none",
                    }}
                  />
                )}
              </div>
            )}

            <div
              style={{
                display: "flex",
                gap: 10,
                justifyContent: "flex-end",
                marginTop: mode !== "view" ? 4 : 0,
              }}
            >
              {mode !== "view" && (
                <button
                  onClick={upload}
                  disabled={
                    loading ||
                    albumKey === "default" ||
                    (mode === "photo" && !file) ||
                    (mode === "summary" && !file && !caption.trim())
                  }
                  style={{
                    background:
                      loading ||
                      albumKey === "default" ||
                      (mode === "photo" && !file) ||
                      (mode === "summary" && !file && !caption.trim())
                        ? "rgba(255,255,255,0.08)"
                        : "#1b76ff",
                    border: "1px solid rgba(160,220,255,0.25)",
                    color: "#d6f2ff",
                    borderRadius: 10,
                    padding: "8px 16px",
                    cursor:
                      loading ||
                      albumKey === "default" ||
                      (mode === "photo" && !file) ||
                      (mode === "summary" && !file && !caption.trim())
                        ? "not-allowed"
                        : "pointer",
                  }}
                >
                  {mode === "summary" ? "发布总结" : "Upload"}
                </button>
              )}
              <button
                onClick={refresh}
                disabled={loading || albumKey === "default"}
                style={{
                  background: "transparent",
                  border: "1px solid rgba(160,220,255,0.25)",
                  color: "#d6f2ff",
                  borderRadius: 10,
                  padding: "8px 16px",
                  cursor:
                    loading || albumKey === "default" ? "not-allowed" : "pointer",
                }}
              >
                Refresh
              </button>
            </div>
          </div>
        </div>

        {error ? (
          <div style={{ color: "#ffb4b4", fontSize: 12 }}>{error}</div>
        ) : null}

        <div
          style={{
            flex: 1,
            overflow: "auto",
            border: "1px dashed rgba(160,220,255,0.22)",
            borderRadius: 12,
            padding: 12,
          }}
        >
          {loading && photos.length === 0 ? (
            <div style={{ opacity: 0.8 }}>Loading...</div>
          ) : photos.length === 0 ? (
            <div style={{ opacity: 0.7 }}>还没有照片，先上传一张。</div>
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))",
                gap: 12,
              }}
            >
              {photos.map((p) => (
                <div
                  key={p.id}
                  style={{
                    border: "1px solid rgba(160,220,255,0.18)",
                    borderRadius: 12,
                    overflow: "hidden",
                    background: "rgba(255,255,255,0.04)",
                  }}
                >
                  <img
                    src={`${apiBase}${p.raw_url}`}
                    style={{ width: "100%", height: 120, objectFit: "cover" }}
                    alt={p.original_filename}
                    loading="lazy"
                  />
                  <div style={{ padding: 10, fontSize: 12, lineHeight: 1.4 }}>
                    <div style={{ fontWeight: 700, marginBottom: 4 }}>
                      {p.caption || "（无文案）"}
                    </div>
                    <div style={{ opacity: 0.85 }}>
                      拍摄时间：{p.shot_time ?? "未知"}
                    </div>
                    <div style={{ opacity: 0.85 }}>
                      拍摄地点：
                      {p.gps_lat != null && p.gps_lon != null
                        ? `${p.gps_lat.toFixed(6)}, ${p.gps_lon.toFixed(6)}`
                        : "未知"}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
