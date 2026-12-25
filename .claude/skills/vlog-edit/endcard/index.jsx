import { AbsoluteFill, Composition, Easing, interpolate, registerRoot, useCurrentFrame, useVideoConfig } from 'remotion';

const THUMB = 'M1 21h4V9H1v12zm22-11c0-1.1-.9-2-2-2h-6.31l.95-4.57.03-.32c0-.41-.17-.79-.44-1.06L14.17 1 7.59 7.59C7.22 7.95 7 8.45 7 9v10c0 1.1.9 2 2 2h9c.83 0 1.54-.5 1.84-1.22l3.02-7.05c.09-.23.14-.47.14-.73v-2z';
const BELL = 'M12 22c1.1 0 2-.9 2-2h-4c0 1.1.89 2 2 2zm6-6v-5c0-3.07-1.64-5.64-4.5-6.32V4c0-.83-.67-1.5-1.5-1.5s-1.5.67-1.5 1.5v.68C7.63 5.36 6 7.92 6 11v5l-2 2v1h16v-1l-2-2z';
const LIKE = 2.2, SUBSCRIBE = 3.5; // seconds of the two clicks
const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' };
const out = { ...clamp, easing: Easing.bezier(0.16, 1, 0.3, 1) };
const move = { ...clamp, easing: Easing.bezier(0.45, 0, 0.2, 1) };

const useSeconds = () => useCurrentFrame() / useVideoConfig().fps;

const Icon = ({ d, size = 30, color, style }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" style={style}><path d={d} fill={color} /></svg>
);

const Burst = ({ x, y, at, color }) => {
  const t = useSeconds() - at;
  return Array.from({ length: 10 }, (_, i) => {
    const a = (i / 10) * Math.PI * 2, r = interpolate(t, [0, 0.55], [50, 105], out);
    return <div key={i} style={{ position: 'absolute', left: x + Math.cos(a) * r * 1.5 - 4, top: y + Math.sin(a) * r * 0.75 - 4, width: 8, height: 8, borderRadius: 4,
      background: color, opacity: t < 0 ? 0 : interpolate(t, [0, 0.15, 0.55], [1, 1, 0], clamp) }} />;
  });
};

const Pill = ({ x, width, enter, click, background, children }) => {
  const t = useSeconds();
  return (
    <div style={{ position: 'absolute', left: x - width / 2, top: 588, width, height: 68, borderRadius: 34, background, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 12,
      fontSize: 27, fontWeight: 600, opacity: interpolate(t, [enter, enter + 0.3], [0, 1], clamp),
      translate: `0px ${interpolate(t, [enter, enter + 0.6], [26, 0], out)}px`,
      scale: String(interpolate(t, [click - 0.1, click, click + 0.12, click + 0.35], [1, 0.92, 1.06, 1], clamp)) }}>
      {children}
    </div>
  );
};

const Cursor = () => {
  const t = useSeconds();
  const at = [1.3, LIKE - 0.15, LIKE + 0.35, SUBSCRIBE - 0.15, SUBSCRIBE + 0.5, SUBSCRIBE + 1.2];
  return (
    <svg width="44" height="44" viewBox="0 0 24 24" style={{ position: 'absolute',
      left: interpolate(t, at, [1240, 846, 846, 1110, 1110, 1230], move), top: interpolate(t, at, [860, 628, 628, 632, 632, 800], move),
      opacity: interpolate(t, [1.3, 1.5, SUBSCRIBE + 0.7, SUBSCRIBE + 1.1], [0, 1, 1, 0], clamp),
      scale: String(Math.min(...[LIKE, SUBSCRIBE].map((c) => interpolate(t, [c - 0.12, c, c + 0.15], [1, 0.82, 1], clamp)))) }}>
      <path d="M5 2l14 11.2-6.3.7 3.6 7-2.7 1.4-3.6-7.1L5 19.5z" fill="#fff" stroke="#111" strokeWidth="1.3" strokeLinejoin="round" />
    </svg>
  );
};

const EndCard = ({ font, weight, size }) => {
  const t = useSeconds();
  const liked = t >= LIKE, subscribed = t >= SUBSCRIBE;
  const ring = t - SUBSCRIBE - 0.1;
  return (
    <AbsoluteFill style={{ background: '#000', color: '#fff', fontFamily: 'Segoe UI' }}>
      <AbsoluteFill style={{ opacity: interpolate(t, [6.2, 6.9], [1, 0], clamp) }}>
        <div style={{ position: 'absolute', width: '100%', top: 470, translate: `0px calc(-50% + ${interpolate(t, [0.2, 1.1], [20, 0], out)}px)`, textAlign: 'center', fontFamily: font, fontWeight: weight, fontSize: size,
          letterSpacing: 1, opacity: interpolate(t, [0.2, 0.9], [0, 1], clamp) }}>Thanks for watching</div>
        <Burst x={823} y={622} at={LIKE} color="#3ea6ff" />
        <Burst x={1072} y={622} at={SUBSCRIBE} color="#ff4d4d" />
        <Pill x={823} width={180} enter={0.8} click={LIKE} background={liked ? '#263850' : '#272727'}>
          <Icon d={THUMB} color={liked ? '#3ea6ff' : '#fff'} style={{ rotate: `${interpolate(t, [LIKE, LIKE + 0.15, LIKE + 0.45], [0, -22, 0], clamp)}deg` }} />
          <span style={{ color: liked ? '#3ea6ff' : '#fff' }}>{liked ? 'Liked' : 'Like'}</span>
        </Pill>
        <Pill x={1072} width={250} enter={0.95} click={SUBSCRIBE} background={subscribed ? '#272727' : '#e62117'}>
          {subscribed && <Icon d={BELL} color="#fff" style={{ transformOrigin: '50% 10%', rotate: `${ring > 0 ? 24 * Math.sin(ring * 22) * Math.exp(-ring * 2.6) : 0}deg` }} />}
          <span>{subscribed ? 'Subscribed' : 'Subscribe'}</span>
        </Pill>
        <Cursor />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

registerRoot(() => <Composition id="endcard" component={EndCard} width={1920} height={1080} fps={60000 / 1001} durationInFrames={420}
  defaultProps={{ font: 'Segoe Script', weight: 700, size: 72 }} />);
