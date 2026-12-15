// The pelican and its bike. Loads the GLB built by Blender and drives everything that moves
// at run time: where it is on the stage, lean, steering, how fast the ride loop plays, the
// cape, the marquee bulbs and the flare when lightning hits the crown.

import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { lightCone } from "./stage.js";

const UP = new THREE.Vector3(0, 1, 0);
const LAMP_DIR = new THREE.Vector3(0, -0.479, 0.878); // 8 degrees below horizontal, in the steer node's frame
const LAMP = 240; // candela of the headlamp
const ANCHORS = [
  "loc_crown", "loc_beak_tip", "loc_grip_L", "loc_grip_R", "loc_hub_front", "loc_hub_rear",
  "loc_lamp", "loc_back", "loc_pedal_L", "loc_pedal_R", "loc_head",
];

const clamp = (value, lo, hi) => Math.min(hi, Math.max(lo, value));

/**
 * @returns {Promise<object>} the rig: root, lean, update(), anchors, contacts, mixer, meta
 */
export async function loadRider(url, envMap, meta) {
  const gltf = await new GLTFLoader().loadAsync(url);
  const root = new THREE.Group(); // where the bike is on the stage (x, z, heading)
  const lean = new THREE.Group(); // rolls about the line where the tyres meet the floor
  root.add(lean);
  lean.add(gltf.scene);

  const materials = new Map();
  const locators = {};
  let cape = null;
  gltf.scene.traverse((node) => {
    if (node.morphTargetInfluences) cape = node;
    if (!node.isMesh) {
      if (node.name.startsWith("loc_")) locators[node.name] = node;
      return;
    }
    node.castShadow = true;
    for (const material of Array.isArray(node.material) ? node.material : [node.material]) {
      materials.set(material.name, material);
    }
  });
  for (const material of materials.values()) {
    material.envMap = envMap;
    material.envMapIntensity = material.name === "gold" ? 1.0 : 0.55;
  }
  const bulbs = meta.bulb_materials.map((name) => materials.get(name));
  const gems = ["ruby", "sapphire", "emerald"].map((name) => materials.get(name));
  const lens = materials.get("lamp");

  const steer = gltf.scene.getObjectByName("steer");
  const steerRest = steer.quaternion.clone();

  // headlamp: a real spot light plus its visible cone, both fixed to the steering assembly
  const lamp = new THREE.SpotLight(0xffd9a0, LAMP, 26, 0.42, 0.75, 2);
  lamp.position.copy(locators.loc_lamp.position);
  const aim = new THREE.Object3D();
  aim.position.copy(lamp.position).addScaledVector(LAMP_DIR, 7.2);
  lamp.target = aim;
  const beam = lightCone([1.0, 0.84, 0.58]);
  const reach = lamp.position.distanceTo(aim.position);
  const spread = reach * Math.tan(lamp.angle) * 0.9;
  beam.position.copy(lamp.position).add(aim.position).multiplyScalar(0.5);
  beam.quaternion.setFromUnitVectors(UP, LAMP_DIR);
  beam.scale.set(spread, reach, spread);
  steer.add(lamp, aim, beam);

  const mixer = new THREE.AnimationMixer(gltf.scene);
  const action = mixer.clipAction(gltf.animations[0]);
  action.play();

  const anchors = ANCHORS.map((name) => locators[name]).filter(Boolean);
  const contacts = [new THREE.Vector3(), new THREE.Vector3()];
  const drop = new THREE.Vector3(0, meta.wheel_r, 0);

  return {
    root,
    lean,
    mixer,
    meta,
    anchors,
    crown: locators.loc_crown,
    steer,
    /** Where the tyres meet the floor, front then rear (world space; the same two vectors every call). */
    contacts() {
      locators.loc_hub_front.getWorldPosition(contacts[0]).sub(drop);
      locators.loc_hub_rear.getWorldPosition(contacts[1]).sub(drop);
      return contacts;
    },
    /**
     * @param dt seconds of real time
     * @param ride the ride state (x, z, heading, steer, lean, speed)
     * @param time stage time in seconds, drives the marquee chase
     * @param flash 0..~1 lightning flash, @param charge 0.35..1 how "electrified" the bike is
     */
    update(dt, ride, time, flash, charge) {
      root.position.set(ride.x, 0, ride.z);
      root.rotation.y = ride.heading;
      lean.rotation.z = -ride.lean;
      steer.quaternion.copy(steerRest);
      steer.rotateY(ride.steer);

      const pace = clamp(ride.speed / meta.nominal_speed, 0, 2.2);
      // the ride loop is authored at the nominal speed; film capture sets `clipTime` for an exact frame
      if (ride.clipTime !== undefined) mixer.setTime(ride.clipTime);
      else mixer.update(dt * pace);
      if (cape) {
        // the cape is keyed for the nominal speed; fan it harder or let it hang with the pace
        const fan = clamp(0.5 + 0.6 * pace, 0.4, 1.7);
        const influences = cape.morphTargetInfluences;
        for (let i = 0; i < influences.length; i++) influences[i] = 0.5 + (influences[i] - 0.5) * fan;
      }

      bulbs.forEach((material, phase) => {
        const wave = 0.5 + 0.5 * Math.cos((time * 2 - phase / 4) * Math.PI * 2);
        material.emissiveIntensity = (0.8 + 2.8 * Math.pow(wave, 5)) * (1 + flash * 2.2);
      });
      const hot = clamp((charge - 0.35) / 0.65, 0, 1);
      const flare = hot * hot * (0.75 + 0.25 * Math.sin(time * 80));
      for (const gem of gems) gem.emissiveIntensity = 0.5 + 9 * flare;
      lens.emissiveIntensity = 6 + 26 * flare;
      lamp.intensity = LAMP * (1 + 2 * flare);
      beam.material.uniforms.uStrength.value = 1 + 2 * flare + flash;
    },
  };
}
