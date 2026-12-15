// The film: the shot list and strike schedule in public/film.json, turned into camera poses,
// strike targets and thunder cues. Pure functions. blender/pelib/film.py mirrors them, so the
// EEVEE render and the three.js capture shoot the same film from the same numbers.
//
// Rider-relative offsets are [forward, left, up] in metres around the point on the floor under
// the bike; the camera always looks at a point carried by the rider.

const clamp = (value, lo, hi) => Math.min(hi, Math.max(lo, value));

/** Film time of frame index `frame` (0-based): frame / fps, exactly. Never add up 1 / fps. */
export function frameTime(frame, fps) {
  return frame / fps;
}

/** The shot that is on screen at film time `t` (the last one at exactly `duration`). */
export function shotAt(schedule, t) {
  return schedule.shots.find((shot) => t < shot.end) ?? schedule.shots.at(-1);
}

/**
 * Where a strike lands. `crown` returns null: those ride along with the rider's crown.
 * `ground` strikes are placed relative to the rider at the strike time.
 */
export function strikeTarget(strike, pose, ringRadius) {
  if (strike.kind === "crown") return null;
  if (strike.kind === "ring") {
    return [ringRadius * Math.sin(strike.angle), 0, ringRadius * Math.cos(strike.angle)];
  }
  const fx = Math.sin(pose.heading);
  const fz = Math.cos(pose.heading);
  const lx = Math.cos(pose.heading);
  const lz = -Math.sin(pose.heading);
  return [pose.x + fx * strike.ahead + lx * strike.side, 0, pose.z + fz * strike.ahead + lz * strike.side];
}

/** Camera for one shot at film time `t`. Returns { position, target, fov } with fov in degrees. */
export function cameraPose(schedule, shot, t, pose) {
  const u = clamp((t - shot.start) / (shot.end - shot.start), 0, 1);
  const fx = Math.sin(pose.heading);
  const fz = Math.cos(pose.heading);
  const lx = Math.cos(pose.heading);
  const lz = -Math.sin(pose.heading);
  const at = (forward, left, up) => [pose.x + fx * forward + lx * left, up, pose.z + fz * forward + lz * left];
  const rider = [pose.x, 1.0, pose.z];
  // a single number, or [from, to] interpolated across the shot
  const span = (value, k) => (Array.isArray(value) ? value[0] + (value[1] - value[0]) * k : value);
  const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);

  switch (shot.name) {
    case "crane":
      return { position: [shot.world[0], shot.world[1] - shot.drop * u, shot.world[2]], target: rider, fov: shot.fov };
    case "chase":
      return { position: at(-shot.back, span(shot.left, u), shot.up), target: at(...shot.look), fov: shot.fov };
    case "closeup":
      return { position: at(span(shot.front, u), shot.left, shot.up), target: at(...shot.look), fov: shot.fov };
    case "pullback": {
      const k = u * u * (3 - 2 * u);
      const to = schedule.shots.find((other) => other.name === shot.to);
      return { position: mix(at(shot.front, shot.left, shot.up), to.world, k), target: rider, fov: span(shot.fov, k) };
    }
    default:
      throw new Error(`film.json: unknown shot "${shot.name}"`);
  }
}

/** Thunder cue for a strike at `position` heard from `listener`. */
export function thunderFor(strike, position, listener) {
  const distance = Math.hypot(position[0] - listener[0], position[1] - listener[1], position[2] - listener[2]);
  return {
    variant: strike.seed % 4,
    delay: 0.1 + distance / 150,
    gain: clamp(1.1 - distance / 40, 0.35, 1),
  };
}
