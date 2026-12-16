import { useEffect, useRef, useState } from "react";
import { Pause, Play, Volume2, VolumeX } from "lucide-react";

const SRC = "https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/38d9a1ed9bfce52a_EasyTally%20Books%20%E2%80%94%2030s%20Reel%20%281080p%29.mp4";

const Ctl = ({ onClick, label, testid, children }) => (
  <button type="button" onClick={onClick} aria-label={label} data-testid={testid}
    className="grid h-11 w-11 place-items-center rounded-full bg-white/90 text-slate-900 shadow-md backdrop-blur transition-transform hover:scale-105">{children}</button>
);

// Round 43: 30-second reel, loads only when scrolled near, plays muted while on screen.
export const PromoVideo = () => {
  const box = useRef(null);
  const vid = useRef(null);
  const [near, setNear] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(true);
  const [started, setStarted] = useState(false);
  const userPaused = useRef(false);

  useEffect(() => {
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) setNear(true);
      const v = vid.current;
      if (!v) return;
      if (e.intersectionRatio >= 0.5 && !userPaused.current) v.play().catch(() => {});
      else if (e.intersectionRatio < 0.2) v.pause();
    }, { threshold: [0, 0.2, 0.5], rootMargin: "200px 0px" });
    if (box.current) io.observe(box.current);
    return () => io.disconnect();
  }, []);

  const toggle = () => {
    const v = vid.current;
    if (!v) return;
    if (v.paused) { userPaused.current = false; v.play().catch(() => {}); } else { userPaused.current = true; v.pause(); }
  };
  const sound = () => { const v = vid.current; if (v) { v.muted = !v.muted; setMuted(v.muted); } };

  return (
    <section className="border-b bg-white" data-testid="landing-promo-video">
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-5 py-16 md:grid-cols-[1fr_auto] md:py-20">
        <div>
          <div className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-600">Watch</div>
          <h2 className="mt-3 font-heading text-3xl font-bold tracking-tight sm:text-4xl" data-testid="promo-video-title">See EasyTally Books in 30 seconds</h2>
          <p className="mt-4 max-w-md text-base text-slate-600">Billing, GST returns, stock and reports in one place, made for Indian businesses and CAs. Tap the speaker to turn the sound on.</p>
        </div>
        <div ref={box} className="relative mx-auto w-[min(78vw,320px)] overflow-hidden rounded-[28px] border-[6px] border-slate-900 bg-slate-900 shadow-2xl" style={{ aspectRatio: "9 / 16" }}>
          <video ref={vid} className="h-full w-full object-cover" poster="/promo-poster.jpg" src={near ? SRC : undefined} preload={near ? "metadata" : "none"}
            muted playsInline loop onPlay={() => setPlaying(true)} onTimeUpdate={(e) => { if (!started && e.currentTarget.currentTime > 0.4) setStarted(true); }} onPause={() => setPlaying(false)} onClick={toggle} data-testid="promo-video-player" />
          {!started && <img src="/promo-poster.jpg" alt="EasyTally Books promo video" width="540" height="960" className="pointer-events-none absolute inset-0 h-full w-full object-cover" data-testid="promo-video-poster" />}
          <div className="absolute bottom-3 right-3 flex gap-2">
            <Ctl onClick={toggle} label={playing ? "Pause" : "Play"} testid="promo-video-play-toggle">{playing ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5" />}</Ctl>
            <Ctl onClick={sound} label={muted ? "Sound on" : "Sound off"} testid="promo-video-sound-toggle">{muted ? <VolumeX className="h-5 w-5" /> : <Volume2 className="h-5 w-5" />}</Ctl>
          </div>
        </div>
      </div>
    </section>
  );
};
