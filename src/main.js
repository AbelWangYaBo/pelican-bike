// 雷霆闪光超绝豪华鹈鹕骑自行车 — entry point.
//
//   (no query)  interactive. Showcase: the pelican rides the ring by itself, the camera orbits.
//               Tab switches to control mode (W/S speed, A/D steer, chase camera).
//   ?film=1     frame capture for the film. No UI, no audio, a fixed 1920x1080 canvas and
//               `window.__film.renderAt(t)`, which steps the whole simulation to film time t
//               from a fixed seed and returns the frame as a data URL. Same t, same pixels.

import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { asset } from "./assets.js";
import { ThunderAudio } from "./audio.js";
import { Cameras } from "./camera.js";
import { cameraPose, frameTime, shotAt, strikeTarget, thunderFor } from "./film.js";
import { mulberry32 } from "./fx/boltgen.js";
import { Lightning } from "./fx/lightning.js";
import { Sparks } from "./fx/sparks.js";
import { SpeedLines } from "./fx/speedlines.js";
import { Trails } from "./fx/trails.js";
import { createInput } from "./input.js";
import { autopilot, createRide, createRideParams, filmPose, stepRide } from "./ride.js";
import { loadRider } from "./rider.js";
import { buildStage } from "./stage.js";
import { createUi } from "./ui.js";

const FILM = new URLSearchParams(location.search).has("film");
const SEED = 20261215;

// Between the scene and the bloom: add the screen flash (it is part of the render, not a DOM
// overlay, so the captured film flashes too) and clean up the HDR buffer. Bloom blurs whatever
// it is given, so a single Inf or NaN pixel - a mirror-sharp specular highlight is enough to
// overflow a half float - would smear across the whole frame.
const HDR_SHADER = {
  uniforms: { tDiffuse: { value: null }, uAmount: { value: 0 }, uClamp: { value: 8 } },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float uAmount;
    uniform float uClamp;
    varying vec2 vUv;
    void main() {
      vec4 color = texture2D(tDiffuse, vUv);
      vec3 rgb = color.rgb + vec3(0.82, 0.88, 1.0) * uAmount * 0.12;
      if (any(isnan(rgb)) || any(isinf(rgb))) rgb = vec3(0.0);
      gl_FragColor = vec4(min(rgb, vec3(uClamp)), color.a);
    }
  `,
};

const ui = createUi();

async function boot() {
  const canvas = document.getElementById("stage");
  const input = createInput();
  const audio = new ThunderAudio();
  const [meta, schedule] = await Promise.all([
    fetch(asset("models/pelican-bike.json")).then((response) => response.json()),
    fetch(asset("film.json")).then((response) => response.json()),
  ]);
  const params = createRideParams(meta);

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(FILM ? 1 : Math.min(window.devicePixelRatio, 1.75));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 600);
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  const flashPass = new ShaderPass(HDR_SHADER);
  composer.addPass(flashPass);
  // only things that really emit (bulbs, lightning, sparks) may bloom; lit white feathers may not
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(1, 1), 0.55, 0.35, 1.6));
  composer.addPass(new OutputPass());

  const stage = await buildStage(scene, renderer, {
    ringRadius: params.ringRadius,
    cloudHeight: schedule.cloudHeight,
  });
  const rider = await loadRider(asset("models/pelican-bike.glb"), stage.envMap, meta);
  scene.add(rider.root);
  const lightning = new Lightning(scene, { cloudHeight: schedule.cloudHeight });
  rider.lean.add(lightning.arcGroup);
  const trails = new Trails(scene);
  const sparks = new Sparks(scene);
  const lines = new SpeedLines(scene);
  const cameras = new Cameras(camera, canvas);

  let viewHeight = 0;
  function resize() {
    const width = FILM ? schedule.width : window.innerWidth;
    const height = FILM ? schedule.height : window.innerHeight;
    viewHeight = height * renderer.getPixelRatio();
    renderer.setSize(width, height, false);
    composer.setSize(width, height);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    sparks.frame(viewHeight, camera.fov);
  }
  window.addEventListener("resize", resize);

  // ---------------------------------------------------------------- simulation
  const ride = createRide(params, filmPose(0, params));
  const sim = { time: 0, frame: 0, mode: "showcase", charge: 0.35, nextStrike: 2.2, strikeIndex: 0, started: false };
  let rng = mulberry32(SEED);
  let sparkDebt = 0;
  const flashFrom = new THREE.Vector3();
  const velocity = new THREE.Vector3();
  const back = new THREE.Vector3();

  function launch(entry, at = null) {
    const where = at ?? strikeTarget(entry, ride, params.ringRadius);
    const target = where?.isVector3 ? where.clone() : where ? new THREE.Vector3(...where) : undefined;
    const weight = entry.kind === "crown" ? 1 : entry.kind === "ground" ? 0.85 : 0.6;
    lightning.strike({
      seed: entry.seed,
      kind: entry.kind,
      weight,
      target: target ? new THREE.Vector3(...target) : undefined,
      follow: entry.kind === "crown" ? rider.crown : undefined,
    });
  }

  function autoStrike() {
    const seed = Math.floor(rng() * 1e6);
    const pick = rng();
    if (pick < 0.5) {
      launch({ kind: "ground", seed, ahead: -0.5 + 3 * rng(), side: (rng() < 0.5 ? -1 : 1) * (1.8 + 1.6 * rng()) });
    } else if (pick < 0.8) {
      launch({ kind: "crown", seed });
    } else {
      launch({ kind: "ring", seed, angle: ride.heading - Math.PI / 2 + 1.2 + 2 * rng() });
    }
  }

  lightning.onImpact = (point, strike) => {
    flashFrom.copy(point);
    if (strike.kind === "crown") {
      sim.charge = 1;
      sparks.burst(point, rng, { count: 160, speed: 4.5 });
    } else {
      lightning.shockwave(point);
      sparks.burst(point, rng, { count: 420, speed: 9 });
    }
    const cue = thunderFor(strike, point.toArray(), camera.position.toArray());
    const local = point.clone().applyMatrix4(camera.matrixWorldInverse); // where it is on screen
    const pan = Math.max(-0.9, Math.min(0.9, (local.x / Math.max(1, -local.z)) * 1.5));
    const variant = strike.kind === "crown" ? strike.seed % 2 : strike.kind === "ring" ? 3 : cue.variant;
    audio.play(variant, { delay: cue.delay, gain: cue.gain * strike.weight, pan });
  };

  /** Advance everything by `dt` to the new stage time `time`. */
  function step(dt) {
    const time = frameTime(sim.frame + 1, schedule.fps); // exact: shots change on the frame of the cut
    if (FILM) {
      Object.assign(ride, filmPose(time, params));
      ride.clipTime = time;
    } else {
      stepRide(ride, sim.mode === "control" ? input.read() : autopilot(ride, params), dt, params);
    }
    if (!FILM && sim.mode === "showcase" && (sim.nextStrike -= dt) <= 0) {
      sim.nextStrike = 2.5 + 1.5 * rng();
      autoStrike();
    }
    const due = schedule.strikes[sim.strikeIndex];
    if (FILM && due && due.t <= time) {
      sim.strikeIndex += 1;
      launch(due);
    }

    lightning.update(dt, time, rng, camera.position);
    sim.charge += (0.35 - sim.charge) * (1 - Math.exp(-dt / 0.9));
    rider.update(dt, ride, time, lightning.flash, sim.charge);
    rider.root.updateMatrixWorld(true);
    lightning.updateArcs(dt, time, rng, rider.anchors, sim.charge);

    velocity.set(Math.sin(ride.heading) * ride.speed, 0, Math.cos(ride.heading) * ride.speed);
    const [front, rear] = rider.contacts();
    trails.now = time;
    trails.push(0, front);
    trails.push(1, rear);
    trails.update(dt, time, ride.speed);

    sparkDebt += ((110 * ride.speed) / params.nominalSpeed) * dt * 2;
    back.copy(velocity).multiplyScalar(-1 / Math.max(ride.speed, 1e-3));
    sparkDebt -= sparks.stream(front, back, rng, sparkDebt / 2);
    sparkDebt -= sparks.stream(rear, back, rng, sparkDebt / 2);
    sparks.update(dt);

    lines.update(dt, rider.root.position, velocity, params.maxSpeed);
    stage.update(dt, time, rider.root.position, lightning.flash, flashFrom, rng);
    if (FILM) filmCamera(time);
    sim.time = time;
    sim.frame += 1;
  }

  function filmCamera(time) {
    const cam = cameraPose(schedule, shotAt(schedule, time), time, ride);
    camera.position.set(...cam.position);
    camera.lookAt(...cam.target);
    const shake = Math.min(1, lightning.flash);
    if (shake > 0.01) {
      camera.position.x += Math.sin(time * 431) * 0.035 * shake;
      camera.position.y += Math.cos(time * 377) * 0.03 * shake;
      camera.rotation.z += Math.sin(time * 523) * 0.004 * shake;
    }
    if (camera.fov !== cam.fov) {
      camera.fov = cam.fov;
      camera.updateProjectionMatrix();
      sparks.frame(viewHeight, cam.fov);
    }
  }

  function render() {
    const flash = Math.min(1, lightning.flash);
    flashPass.uniforms.uAmount.value = flash * 0.8;
    renderer.toneMappingExposure = 1 + 0.12 * flash;
    composer.render();
  }

  function reset() {
    rng = mulberry32(SEED);
    Object.assign(sim, { time: 0, frame: 0, charge: 0.35, nextStrike: 2.2, strikeIndex: 0 });
    sparkDebt = 0;
    lightning.reset();
    trails.reset();
    sparks.reset();
    lines.reset();
    stage.reset();
    Object.assign(ride, filmPose(0, params), { clipTime: 0 });
    rider.update(0, ride, 0, 0, sim.charge);
    rider.root.updateMatrixWorld(true);
    lightning.update(0, 0, rng);
    lightning.updateArcs(0, 0, rng, rider.anchors, sim.charge);
    velocity.set(0, 0, 0);
    lines.update(0, rider.root.position, velocity, params.maxSpeed);
    stage.update(0, 0, rider.root.position, 0, flashFrom, rng);    filmCamera(0);
  }

  function renderAt(t) {
    const frame = Math.round(t * schedule.fps);
    if (frame !== sim.frame + 1) reset();
    while (sim.frame < frame) step(1 / schedule.fps);
    render();
    return canvas.toDataURL("image/jpeg", 0.94);
  }

  // ---------------------------------------------------------------- film capture
  if (FILM) {
    document.getElementById("app").dataset.film = "true";
    resize();
    reset();
    render();
    window.__film = { ready: true, renderAt };
    return;
  }

  // ---------------------------------------------------------------- interactive
  const setMode = (mode) => {
    sim.mode = mode;
    cameras.setMode(mode);
    ui.setMode(mode);
  };
  const strikeCrown = () => launch({ kind: "crown", seed: Math.floor(rng() * 1e6) });
  const setMuted = (muted) => {
    audio.muted = muted;
    ui.setMuted(muted);
  };
  const nextMode = () => setMode(sim.mode === "showcase" ? "control" : "showcase");

  ui.on("enter", () => {
    audio.start().catch((error) => console.error("audio unavailable:", error));
    cameras.open(ride);
    ui.open();
    sim.started = true;
  });
  ui.on("mode", nextMode);
  input.on("toggle", nextMode);
  ui.on("bolt", strikeCrown);
  input.on("bolt", strikeCrown);
  ui.on("mute", () => setMuted(!audio.muted));
  input.on("mute", () => setMuted(!audio.muted));

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  const floor = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  const hit = new THREE.Vector3();
  input.on("floor", (event) => {
    pointer.set((event.clientX / window.innerWidth) * 2 - 1, -(event.clientY / window.innerHeight) * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    if (raycaster.ray.intersectPlane(floor, hit)) {         // wherever the click lands, near or far
      launch({ kind: "ground", seed: Math.floor(rng() * 1e6) }, hit);
    }
  });

  const shake = new THREE.Vector3();
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    if (sim.started) {
      step(dt);
      if (cameras.update(dt, ride, params.maxSpeed)) sparks.frame(viewHeight, camera.fov);
      ui.speed(ride.speed * 3.6, params.maxSpeed * 3.6);
      // a little camera shake on a strike, undone after rendering so the orbit is not disturbed
      const amount = Math.min(1, lightning.flash);
      shake.set(Math.sin(sim.time * 431), Math.cos(sim.time * 377), 0).multiplyScalar(0.04 * amount);
      camera.position.add(shake);
      camera.rotation.z += Math.sin(sim.time * 523) * 0.004 * amount;
      render();
      camera.position.sub(shake);
    }
    requestAnimationFrame(frame);
  }

  resize();
  camera.position.set(6, 4.5, 14);
  camera.lookAt(0, 1, params.ringRadius);
  render(); // compile shaders behind the curtain
  ui.ready();
  requestAnimationFrame(frame);

  // handle for automated checks and for poking from the console
  window.__app = {
    params, sim, ride, camera, lightning, renderer, scene, composer, setMode, strikeCrown, step,
    /** Render right now and return the canvas as a data URL (the canvas is read in the same task). */
    snapshot: () => {
      render();
      return canvas.toDataURL("image/jpeg", 0.92);
    },
  };
}

boot().catch((error) => {
  console.error(error);
  ui.fail(`无法开场：${error.message}`);
});
