// Ride model of the bicycle: kinematics, lean, the ring autopilot and the film path.
// Pure functions on plain objects (no three.js), so they run under `node --test`.
//
// World frame (three.js): +Y up. `heading` is the yaw about +Y, with 0 facing +Z and
// forward = (sin heading, 0, cos heading). Steering left is positive.

export const G = 9.81;
const DEG = Math.PI / 180;

const clamp = (value, lo, hi) => Math.min(hi, Math.max(lo, value));

/** `meta` is public/models/pelican-bike.json, as written by the asset build. */
export function createRideParams(meta, overrides = {}) {
  return {
    wheelbase: meta.wheelbase,
    nominalSpeed: meta.nominal_speed,
    ringRadius: meta.ring_radius,
    loopSeconds: meta.loop_seconds,
    maxSpeed: 11.11, // m/s = 40 km/h
    accel: 4.5,
    brake: 7.0,
    drag: 0.012,
    steerMax: 28 * DEG,
    leanMax: 25 * DEG,
    leanScale: 0.6, // staged lean: a physically exact 24 degrees on the ring reads as over the top
    ...overrides,
  };
}

export function createRide(params, pose = {}) {
  return { x: 0, z: 0, heading: 0, speed: 0, steer: 0, lean: 0, yawRate: 0, distance: 0, ...pose };
}

/** Full steering lock at this speed (narrower as the bike goes faster). */
export function steerLimit(speed, params) {
  return params.steerMax / (1 + speed / 14);
}

/** Advance the bicycle model by one step with a fixed steering angle. */
export function stepKinematics(state, steerAngle, dt, wheelbase) {
  const yawRate = Math.abs(steerAngle) > 1e-9 ? (state.speed * Math.tan(steerAngle)) / wheelbase : 0;
  state.heading += yawRate * dt;
  state.x += Math.sin(state.heading) * state.speed * dt;
  state.z += Math.cos(state.heading) * state.speed * dt;
  state.yawRate = yawRate;
  state.distance += state.speed * dt;
}

/** Lean into the turn: atan(centripetal acceleration / g), softened and capped. */
export function leanFor(speed, yawRate, params) {
  return clamp(Math.atan((speed * yawRate) / G) * params.leanScale, -params.leanMax, params.leanMax);
}

/**
 * One step of the ride. `input.throttle` is -1..1 (negative = brake), `input.steer` is -1..1 of
 * the steering lock at the current speed.
 */
export function stepRide(state, input, dt, params) {
  const target = clamp(input.steer, -1, 1) * steerLimit(state.speed, params);
  state.steer += (target - state.steer) * (1 - Math.exp(-dt * 8));
  const throttle = clamp(input.throttle, -1, 1);
  const accel = throttle > 0 ? throttle * params.accel : throttle * params.brake;
  state.speed = clamp(state.speed + (accel - params.drag * state.speed * state.speed) * dt, 0, params.maxSpeed);
  stepKinematics(state, state.steer, dt, params.wheelbase);
  state.lean += (leanFor(state.speed, state.yawRate, params) - state.lean) * (1 - Math.exp(-dt * 5));
}

/**
 * Showcase-mode rider: pure pursuit towards a point on the stage ring ahead. Returns the same
 * { throttle, steer } a player would give, so both modes share one ride model and switching
 * modes never jumps.
 */
export function autopilot(state, params) {
  const phi = Math.atan2(state.x, state.z);
  const lookAhead = clamp(2.5 + 0.6 * state.speed, 3, 8);
  const dx = params.ringRadius * Math.sin(phi + lookAhead / params.ringRadius) - state.x;
  const dz = params.ringRadius * Math.cos(phi + lookAhead / params.ringRadius) - state.z;
  const distance = Math.hypot(dx, dz);
  const bearing = Math.atan2(dx, dz) - state.heading;
  const alpha = Math.atan2(Math.sin(bearing), Math.cos(bearing)); // signed angle to the target, wrapped
  const steerAngle = Math.atan((2 * params.wheelbase * Math.sin(alpha)) / distance);
  return {
    throttle: clamp((params.nominalSpeed - state.speed) * 0.8, 0, 1),
    steer: steerAngle / steerLimit(state.speed, params),
  };
}

/** Seconds for one lap of the ring at the nominal speed (an exact number of ride loops). */
export function filmLapSeconds(params) {
  return (2 * Math.PI * params.ringRadius) / params.nominalSpeed;
}

/** Exact pose on the ring at film time `t`: counter-clockwise, constant nominal speed. */
export function filmPose(t, params) {
  const phi = (params.nominalSpeed * t) / params.ringRadius;
  return {
    x: params.ringRadius * Math.sin(phi),
    z: params.ringRadius * Math.cos(phi),
    heading: phi + Math.PI / 2,
    speed: params.nominalSpeed,
    steer: Math.atan(params.wheelbase / params.ringRadius),
    lean: leanFor(params.nominalSpeed, params.nominalSpeed / params.ringRadius, params),
  };
}
