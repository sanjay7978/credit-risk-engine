/**
 * Realistic crystal sculpture for the landing hero (lazy chunk: three, react-three-fiber,
 * drei, postprocessing).
 *
 * Every held-out application is counted in one crystal: distance from the center is its
 * calibrated PD, position around the circle is its credit-to-income percentile, height is
 * how many applications share that cell. Crystals are physically based glass tinted from
 * inside by their policy band; emissive rings mark the 10% and 20% thresholds. The stage is a
 * glossy reflective floor under a procedural studio light rig (no network fetches), with
 * bloom, vignette, grain and AgX tone mapping. Quality adapts to the device; the scene renders
 * only while on screen.
 */
import { Environment, Lightformer, MeshReflectorMaterial, PerformanceMonitor } from '@react-three/drei';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Bloom, EffectComposer, Noise, ToneMapping, Vignette } from '@react-three/postprocessing';
import { BlendFunction, ToneMappingMode } from 'postprocessing';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

import { BAND_GLASS, bandForRing, crystalFor, describeCell, radiusForPd } from './sculpture';

const STAGE = '#060709';
const BANDS = ['APPROVE', 'MANUAL_REVIEW', 'REJECT'];
const clamp01 = (v) => Math.min(1, Math.max(0, v));

// Imperative DOM updates for the overlay labels (called every frame; React never re-renders).
const scratch = new THREE.Vector3();
function placeOverlay(el, point, object, camera, size) {
  if (!el) return;
  if (!point) {
    el.style.opacity = '0';
    return;
  }
  scratch.set(point[0], point[1], point[2]).applyMatrix4(object.matrixWorld).project(camera);
  el.style.transform = `translate3d(${((scratch.x + 1) / 2) * size.width}px, ${((1 - scratch.y) / 2) * size.height}px, 0)`;
  el.style.opacity = scratch.z < 1 ? '1' : '0';
}
function setOverlayText(el, text) {
  if (el) el.textContent = text;
}

// three.js renders what transmissive glass refracts into a mipmapped buffer; no other render
// target in this scene (composer, reflections) is mipmapped.
function showOnlyInRefraction(renderer, scene, camera, geometry, material) {
  const refraction = renderer.getRenderTarget()?.texture?.generateMipmaps === true;
  material.colorWrite = refraction;
  material.depthWrite = refraction;
}
const easeOutCubic = (t) => 1 - (1 - t) ** 3;
const easeInOutSine = (t) => (1 - Math.cos(Math.PI * t)) / 2;

/**
 * Smooth path through three keyframes: `a` at u = 0, `b` at u = k and `c` at u = 1. Cubic Hermite
 * segments share the tangent at `b` (set by its neighbours), so the camera keeps moving through
 * the close-up instead of stopping there between two separate eases. Where `b` is a turning
 * point (the aim dips, then rises) the tangent there is flat, so the path never overshoots.
 */
function hermite(p0, p1, m0, m1, s) {
  const s2 = s * s;
  const s3 = s2 * s;
  return (2 * s3 - 3 * s2 + 1) * p0 + (s3 - 2 * s2 + s) * m0 + (3 * s2 - 2 * s3) * p1 + (s3 - s2) * m1;
}
function through(a, b, c, k, u) {
  const slope = (b - a) * (c - b) > 0 ? c - a : 0;
  if (u <= k) return hermite(a, b, b - a, slope * k, u / k);
  return hermite(b, c, slope * (1 - k), c - b, (u - k) / (1 - k));
}

function Crystals({ cells, meta, band, onHover }) {
  const mesh = useRef(null);
  const intro = useRef(0);
  const settled = useRef(false);
  const geometry = useMemo(() => {
    const g = new RoundedBoxGeometry(1, 1, 1, 3, 0.08);
    g.translate(0, 0.5, 0); // grow up from the floor
    return g;
  }, []);
  useEffect(() => () => geometry.dispose(), [geometry]);
  const placements = useMemo(() => cells.map((cell) => crystalFor(cell, meta)), [cells, meta]);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const write = (progress) => {
    const m = mesh.current;
    placements.forEach((p, i) => {
      const grow = easeOutCubic(clamp01(progress * 1.4 - p.radiusNorm * 0.65));
      dummy.position.set(p.x, 0, p.z);
      dummy.rotation.set(0, p.rotationY, 0);
      dummy.scale.set(p.width, Math.max(0.001, p.height * grow), p.depth);
      dummy.updateMatrix();
      m.setMatrixAt(i, dummy.matrix);
    });
    m.instanceMatrix.needsUpdate = true;
  };

  useLayoutEffect(() => write(intro.current));
  useFrame((_, delta) => {
    if (settled.current) return;
    intro.current = Math.min(1, intro.current + delta / 2.8);
    write(intro.current);
    if (intro.current >= 1) {
      settled.current = true;
      mesh.current.computeBoundingSphere(); // so hover hits the grown crystals
    }
  });

  return (
    <instancedMesh
      ref={mesh}
      args={[geometry, undefined, placements.length]}
      onPointerMove={(event) => {
        event.stopPropagation();
        onHover(cells[event.instanceId], placements[event.instanceId]);
      }}
      onPointerOut={() => onHover(null)}
    >
      <meshPhysicalMaterial
        color="#ffffff"
        transmission={1}
        thickness={1.1}
        roughness={0.06}
        ior={1.5}
        clearcoat={1}
        clearcoatRoughness={0.04}
        attenuationColor={BAND_GLASS[band]}
        attenuationDistance={1.25}
        specularIntensity={1}
        envMapIntensity={1.35}
      />
    </instancedMesh>
  );
}

function ThresholdRing({ radius, color }) {
  const glow = useMemo(() => new THREE.Color(color).multiplyScalar(4.5), [color]);
  return (
    <mesh rotation-x={-Math.PI / 2} position-y={0.015}>
      <torusGeometry args={[radius, 0.018, 12, 256]} />
      <meshBasicMaterial color={glow} toneMapped={false} />
    </mesh>
  );
}

/**
 * Projects anchor points (in the sculpture's own space) to the screen every frame and moves
 * the DOM labels there, so labels and the hover tooltip track the turning sculpture without
 * re-rendering React.
 */
function OverlayTracker({ overlay, anchors }) {
  const ref = useRef(null);
  useFrame(({ camera, size }) => {
    placeOverlay(overlay.ring10.current, anchors.ring10, ref.current, camera, size);
    placeOverlay(overlay.ring20.current, anchors.ring20, ref.current, camera, size);
    placeOverlay(overlay.tip.current, anchors.tip.current, ref.current, camera, size);
  });
  return <group ref={ref} />;
}

function useEdgeFade() {
  // Alpha map: the floor is solid under the sculpture and fades out toward its edges, so the
  // page's dotted backdrop shows beyond it.
  const texture = useMemo(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 256;
    canvas.height = 256;
    const ctx = canvas.getContext('2d');
    const gradient = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
    gradient.addColorStop(0, '#ffffff');
    gradient.addColorStop(0.6, '#ffffff');
    gradient.addColorStop(1, '#000000');
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, 256, 256);
    return new THREE.CanvasTexture(canvas);
  }, []);
  useEffect(() => () => texture.dispose(), [texture]);
  return texture;
}

function Floor({ quality }) {
  const fade = useEdgeFade();
  return (
    <mesh rotation-x={-Math.PI / 2}>
      <planeGeometry args={[34, 34]} />
      {quality === 'high' ? (
        <MeshReflectorMaterial
          blur={[420, 120]}
          resolution={512}
          mixBlur={1}
          mixStrength={2.6}
          mixContrast={1.1}
          roughness={0.9}
          depthScale={1.1}
          minDepthThreshold={0.4}
          maxDepthThreshold={1.4}
          color="#0a0b0e"
          metalness={0.55}
          mirror={0.7}
          alphaMap={fade}
          transparent
        />
      ) : (
        <meshStandardMaterial color="#0a0b0e" roughness={0.55} metalness={0.5} alphaMap={fade} transparent />
      )}
    </mesh>
  );
}

/**
 * The canvas is transparent so the page's dotted backdrop shows around the sculpture. With a
 * transparent canvas, three.js fills what the glass refracts with half-white, which washes the
 * crystals out; this dark shell is drawn only into that refraction buffer, so the glass keeps
 * its obsidian depth while nothing is drawn on screen around it.
 */
function RefractionBackdrop() {
  return (
    <mesh onBeforeRender={showOnlyInRefraction}>
      <sphereGeometry args={[70, 32, 16]} />
      <meshBasicMaterial color={STAGE} side={THREE.BackSide} fog={false} />
    </mesh>
  );
}

/**
 * The on-screen floor fades out at its edges, which makes it transparent, and three.js leaves
 * transparent objects out of what glass refracts. This opaque twin of the glossy floor is
 * drawn only into the refraction buffer, so the crystals still pick up the floor's light.
 */
function RefractionFloor() {
  return (
    <mesh rotation-x={-Math.PI / 2} position-y={-0.002} onBeforeRender={showOnlyInRefraction}>
      <planeGeometry args={[34, 34]} />
      <meshStandardMaterial color="#0a0b0e" roughness={0.9} metalness={0.55} />
    </mesh>
  );
}

function StudioLights() {
  // A procedural studio: overhead softbox, warm and cool strip lights behind, a ring light
  // (round highlights in the glass) and a dim front fill. Rendered once into the env map.
  return (
    <Environment resolution={256} frames={1} background={false}>
      <Lightformer form="rect" intensity={2.4} color="#ffffff" scale={[14, 7]} position={[0, 9, 0]} rotation-x={Math.PI / 2} />
      <Lightformer form="rect" intensity={4} color="#cfe0ff" scale={[1.2, 9]} position={[-7, 3, -5]} target={[0, 0, 0]} />
      <Lightformer form="rect" intensity={4} color="#ffe3c4" scale={[1.2, 9]} position={[7, 3, -5]} target={[0, 0, 0]} />
      <Lightformer form="ring" intensity={3} color="#ffffff" scale={7} position={[0, 6, -12]} target={[0, 0, 0]} />
      <Lightformer form="rect" intensity={0.7} color="#ffffff" scale={[16, 2]} position={[0, 1.5, 12]} target={[0, 0, 0]} />
    </Environment>
  );
}

/**
 * Drag to spin: horizontal drags turn the sculpture, vertical drags tilt it (within limits).
 * On release it keeps spinning with momentum that decays back into the slow auto-orbit, and
 * the tilt eases back to the resting angle. Touch: horizontal swipes spin, vertical swipes
 * still scroll the page (touch-action: pan-y on the canvas).
 */
function useDragSpin() {
  const gl = useThree((state) => state.gl);
  const drag = useRef({ active: false, x: 0, y: 0, spin: 0, velocity: 0, tilt: 0 });
  useEffect(() => {
    const el = gl.domElement;
    const d = drag.current;
    const down = (event) => {
      d.active = true;
      d.x = event.clientX;
      d.y = event.clientY;
      d.velocity = 0;
      el.setPointerCapture?.(event.pointerId);
      el.classList.add('is-dragging');
    };
    const move = (event) => {
      if (!d.active) return;
      const dx = event.clientX - d.x;
      const dy = event.clientY - d.y;
      d.x = event.clientX;
      d.y = event.clientY;
      d.spin += dx * 0.008;
      d.velocity = dx * 0.008;
      d.tilt = Math.min(0.45, Math.max(-0.3, d.tilt + dy * 0.004));
    };
    const up = (event) => {
      d.active = false;
      el.releasePointerCapture?.(event.pointerId);
      el.classList.remove('is-dragging');
    };
    el.addEventListener('pointerdown', down);
    el.addEventListener('pointermove', move);
    el.addEventListener('pointerup', up);
    el.addEventListener('pointercancel', up);
    return () => {
      el.removeEventListener('pointerdown', down);
      el.removeEventListener('pointermove', move);
      el.removeEventListener('pointerup', up);
      el.removeEventListener('pointercancel', up);
    };
  }, [gl]);
  // Advance momentum by one frame and return the current drag state.
  return useCallback((delta) => {
    const d = drag.current;
    if (!d.active) {
      d.spin += d.velocity;
      d.velocity *= Math.pow(0.04, delta);
      d.tilt *= Math.pow(0.35, delta);
    }
    return d;
  }, []);
}

/**
 * Camera framings. Wide screens (the layout's 1024px breakpoint) put the copy above a centered
 * stage, so the camera aims above the sculpture to set it low in the frame. Narrower screens
 * stack the copy below the sculpture, so the camera aims low to lift it to the top; portrait
 * screens also step back. `fit` backs the camera off on unusually narrow canvases so the
 * sculpture's width stays in view.
 *
 * The stage framing also zooms: as the pinned hero scrolls, the camera glides from the wide
 * view to `zoom` (a close-up of the green crown) over the first half, then `dive`s on into the
 * crown's green glow, while the sculpture turns by `turn` radians.
 * The page then fades the scene out. The other framings dolly in a little as the hero scrolls
 * away.
 */
const FRAMES = {
  stage: {
    distance: 23,
    height: 10.5,
    aim: 3.5,
    fit: 24,
    zoom: { distance: 9, height: 5.5, aim: 1, aimZ: 0, until: 0.5 },
    // Ends just above the crown (crystals reach 3.3), so it never clips glass, looking across it
    // at the far glowing wall (`aimZ` behind the center keeps the chrome core out of frame).
    dive: { distance: 3, height: 4.6, aim: 1.8, aimZ: -2.5, until: 0.85 },
    turn: 0.9,
  },
  stacked: { distance: 24, height: 12, aim: -1.5, fit: 24 },
  portrait: { distance: 38, height: 14, aim: -2.4, fit: 0 },
};
function frameFor({ width, height }) {
  if (width >= 1024) return FRAMES.stage;
  return width / height < 1 ? FRAMES.portrait : FRAMES.stacked;
}

function Rig({ scroll, children }) {
  const group = useRef(null);
  const stepDrag = useDragSpin();
  useFrame((state, delta) => {
    const { camera, size, pointer } = state;
    const frame = frameFor(size);
    const g = group.current;
    // Slow auto-orbit, plus any spin and momentum from dragging.
    const d = stepDrag(delta);
    const progress = scroll.current;
    // One eased parameter for the whole zoom and dive (0 when the frame has none); the close-up
    // keyframe sits where the zoom used to end.
    const u = frame.zoom ? easeInOutSine(clamp01(progress / frame.dive.until)) : 0;
    const k = frame.zoom ? easeInOutSine(frame.zoom.until / frame.dive.until) : 0;
    g.userData.orbit = (g.userData.orbit ?? 0) + delta * 0.05;
    const ease = Math.min(1, delta * (d.active ? 10 : 3));
    // Hovering leans the sculpture toward the pointer; dragging takes over while held.
    const lean = d.active ? 0 : pointer.x * 0.45;
    const pitch = d.active ? 0 : -pointer.y * 0.12;
    const turn = frame.turn ? frame.turn * u : 0;
    g.rotation.y += (g.userData.orbit + d.spin + lean + turn - g.rotation.y) * ease;
    g.rotation.x += (d.tilt + pitch - g.rotation.x) * ease;
    // Scroll moves the camera: the stage zooms and dives along one smooth path, the other
    // framings dolly in and down. Progress already glides with the scroll (SculptureStage); the
    // per-frame easing here only softens what is left.
    const wide = Math.max(frame.distance, frame.fit / (size.width / size.height));
    const along = (key, start) => through(start, frame.zoom[key], frame.dive[key], k, u);
    const distance = frame.zoom ? along('distance', wide) : wide - progress * 4;
    const height = frame.zoom ? along('height', frame.height) : frame.height - progress * 3.6;
    const target = frame.zoom ? along('aim', frame.aim) : frame.aim;
    const targetZ = frame.zoom ? along('aimZ', 0) : 0;
    const follow = Math.min(1, delta * 4);
    camera.position.z += (distance - camera.position.z) * follow;
    camera.position.y += (height - camera.position.y) * follow;
    const aim = g.userData.aim ?? target;
    const aimZ = g.userData.aimZ ?? targetZ;
    g.userData.aim = aim + (target - aim) * follow;
    g.userData.aimZ = aimZ + (targetZ - aimZ) * follow;
    camera.lookAt(0, g.userData.aim, g.userData.aimZ);
    // Fog starts at the sculpture and fades its far side, wherever the camera is (phones sit
    // further back than desktops).
    const reach = camera.position.length();
    state.scene.fog.near = reach - 0.1;
    state.scene.fog.far = reach + 21.9;
  });
  return <group ref={group}>{children}</group>;
}

function Scene({ data, scroll, quality, onQuality, overlay }) {
  const { meta, cells } = data;
  const tipAnchor = useRef(null);
  const anchors = useMemo(() => ({
    ring10: [0, 0.05, radiusForPd(meta.thresholds.approve_threshold, meta) + 0.05],
    ring20: [0, 0.05, radiusForPd(meta.thresholds.review_threshold, meta) + 0.05],
    tip: tipAnchor,
  }), [meta]);
  const onHover = (cell, placement) => {
    if (!cell) {
      tipAnchor.current = null;
      return;
    }
    setOverlayText(overlay.tip.current, describeCell(cell, meta).text);
    tipAnchor.current = [placement.x, placement.height + 0.18, placement.z];
  };
  const byBand = useMemo(() => {
    const groups = Object.fromEntries(BANDS.map((b) => [b, []]));
    for (const cell of cells) groups[bandForRing(cell[0], meta)].push(cell);
    return groups;
  }, [cells, meta]);

  return (
    <>
      <fog attach="fog" args={[STAGE, 18, 40]} />
      <RefractionBackdrop />
      <PerformanceMonitor onDecline={() => onQuality('low')} onIncline={() => onQuality('high')} onFallback={() => onQuality('low')} flipflops={2} />
      <Rig scroll={scroll}>
        {BANDS.map((band) => byBand[band].length > 0 && (
          <Crystals key={band} band={band} cells={byBand[band]} meta={meta} onHover={onHover} />
        ))}
        <ThresholdRing radius={radiusForPd(meta.thresholds.approve_threshold, meta)} color={BAND_GLASS.MANUAL_REVIEW} />
        <ThresholdRing radius={radiusForPd(meta.thresholds.review_threshold, meta)} color={BAND_GLASS.REJECT} />
        <OverlayTracker overlay={overlay} anchors={anchors} />
        <Floor quality={quality} />
        <RefractionFloor />
        <mesh position={[0, 0.62, 0]}>
          <sphereGeometry args={[0.6, 64, 64]} />
          <meshPhysicalMaterial color="#d9dee7" metalness={1} roughness={0.07} clearcoat={1} envMapIntensity={1.5} />
        </mesh>
      </Rig>

      <StudioLights />
      <EffectComposer multisampling={quality === 'high' ? 4 : 0}>
        <Bloom mipmapBlur luminanceThreshold={1} luminanceSmoothing={0.2} intensity={1.15} radius={0.75} />
        <Vignette offset={0.3} darkness={0.8} />
        <Noise opacity={0.05} blendFunction={BlendFunction.OVERLAY} />
        <ToneMapping mode={ToneMappingMode.AGX} />
      </EffectComposer>
    </>
  );
}

export default function CrystalSculpture({ data, active, scroll }) {
  const [quality, setQuality] = useState('high');
  const ring10 = useRef(null);
  const ring20 = useRef(null);
  const tip = useRef(null);
  const overlay = useMemo(() => ({ ring10, ring20, tip }), []);
  return (
    <>
      <Canvas
        className="sculpture__canvas"
        flat
        frameloop={active ? 'always' : 'never'}
        dpr={quality === 'high' ? [1, 1.5] : 1}
        camera={{ position: [0, 10.5, 23], fov: 30 }}
        gl={{ antialias: false, alpha: true, powerPreference: 'high-performance' }}
        aria-hidden="true"
      >
        <Scene data={data} scroll={scroll} quality={quality} onQuality={setQuality} overlay={overlay} />
      </Canvas>
      <div className="sculpture__overlay" aria-hidden="true">
        <span ref={ring10} className="sculpture__ring-label">PD 10%</span>
        <span ref={ring20} className="sculpture__ring-label">PD 20%</span>
        <span ref={tip} className="sculpture__tip" />
      </div>
    </>
  );
}
