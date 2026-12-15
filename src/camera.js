// Two cameras sharing one PerspectiveCamera.
//   showcase: orbits the rider (drag / wheel), follows it around the ring, drifts when idle
//   control:  chase camera with a little lag, wider as the bike gets faster

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const UP = new THREE.Vector3(0, 1, 0);
const START = new THREE.Vector3(9.5, 5.4, 8.8); // the intro starts here, relative to the rider
const SHOWCASE = new THREE.Vector3(3.7, 2.1, 3.6); // and settles here
const CHASE = new THREE.Vector3(0.9, 1.75, -4.4); // control mode, in the rider's frame
const LOOK_AHEAD = new THREE.Vector3(0, 1.05, 2.2);
const INTRO_SECONDS = 2.8;
const IDLE_BEFORE_DRIFT = 4;

export class Cameras {
  constructor(camera, dom) {
    this.camera = camera;
    this.mode = "showcase";
    this.intro = 1;
    this.idle = 0;
    this.fov = 45;
    this.wantedFov = 45;
    this.chasing = false;
    const controls = (this.controls = new OrbitControls(camera, dom));
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enablePan = false;
    controls.minDistance = 2.4;
    controls.maxDistance = 22;
    controls.minPolarAngle = 0.12;
    controls.maxPolarAngle = Math.PI / 2 - 0.05;
    controls.autoRotateSpeed = 0.55;
    controls.enabled = false;
    controls.addEventListener("start", () => {
      this.idle = 0;
    });
    this.focus = new THREE.Vector3();
    this.ground = new THREE.Vector3();
    this.offset = new THREE.Vector3();
    this.chase = new THREE.Vector3();
  }

  /** Called when the curtain opens: place the camera for the intro dolly. */
  open(ride) {
    this.focus.set(ride.x, 1.0, ride.z);
    this.intro = 0;
    this.mode = "showcase";
    this.controls.enabled = false;
    this.camera.position.copy(this.focus).add(START);
    this.camera.lookAt(this.focus);
  }

  setMode(mode) {
    this.mode = mode;
    this.chasing = false;
    this.controls.enabled = mode === "showcase" && this.intro >= 1;
  }

  /** @returns true when the field of view changed (point sprites are sized from it) */
  update(dt, ride, topSpeed) {
    this.idle += dt;
    this.ground.set(ride.x, 0, ride.z);
    if (this.mode === "showcase") {
      this.focus.set(ride.x, 1.0, ride.z);
      this.wantedFov = 45;
      if (this.intro < 1) {
        this.intro = Math.min(1, this.intro + dt / INTRO_SECONDS);
        const k = this.intro * this.intro * (3 - 2 * this.intro);
        this.camera.position.copy(this.focus).add(this.offset.copy(START).lerp(SHOWCASE, k));
        this.camera.lookAt(this.focus);
        if (this.intro >= 1) {
          this.controls.target.copy(this.focus);
          this.controls.enabled = true;
          this.controls.update();
        }
      } else {
        // carry the orbit along with the rider so the framing the user chose is kept
        this.offset.copy(this.focus).sub(this.controls.target);
        this.controls.target.copy(this.focus);
        this.camera.position.add(this.offset);
        this.controls.autoRotate = this.idle > IDLE_BEFORE_DRIFT;
        this.controls.update();
      }
    } else {
      if (!this.chasing) {
        this.chasing = true;
        this.chase.copy(this.camera.position);
      }
      const wanted = this.offset.copy(CHASE).applyAxisAngle(UP, ride.heading).add(this.ground);
      this.chase.lerp(wanted, 1 - Math.exp(-dt * 3.4));
      this.camera.position.copy(this.chase);
      this.camera.lookAt(this.offset.copy(LOOK_AHEAD).applyAxisAngle(UP, ride.heading).add(this.ground));
      this.wantedFov = 50 + 12 * Math.min(1, ride.speed / topSpeed);
    }
    this.fov += (this.wantedFov - this.fov) * Math.min(1, dt * 3);
    if (Math.abs(this.camera.fov - this.fov) > 1e-3) {
      this.camera.fov = this.fov;
      this.camera.updateProjectionMatrix();
      return true;
    }
    return false;
  }
}
