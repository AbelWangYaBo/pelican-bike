// The stage: black marble that mirrors everything, a golden ring with its marquee bulbs, a
// storm sky that lights up from inside, and the follow spots that track the rider.
// Floor and sky come from public/textures (written by blender/make_textures.py): the same
// images the EEVEE film uses, so both films stand on the same stage.

import * as THREE from "three";
import { Reflector } from "three/addons/objects/Reflector.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { asset } from "./assets.js";

const BULBS = 288;
const COMETS = 3;
const MARBLE_PERIOD = 19.2; // metres per repeat of the marble texture
const HORIZON = [0.03, 0.016, 0.052]; // linear colour of the sky at eye level, and of the far floor

function marble(ringRadius, texture) {
  const material = new THREE.MeshPhysicalMaterial({
    color: 0xffffff,
    roughness: 0.38,
    metalness: 0,
    transparent: true,
    envMapIntensity: 0.12,
  });
  material.onBeforeCompile = (shader) => {
    shader.uniforms.uRing = { value: ringRadius };
    shader.uniforms.uMarble = { value: texture };
    shader.vertexShader = `varying vec3 vStagePos;\n${shader.vertexShader.replace(
      "#include <worldpos_vertex>",
      "#include <worldpos_vertex>\n vStagePos = (modelMatrix * vec4(transformed, 1.0)).xyz;",
    )}`;
    shader.fragmentShader = `varying vec3 vStagePos;\nuniform float uRing;\nuniform sampler2D uMarble;\n${shader.fragmentShader
      .replace(
        "#include <color_fragment>",
        /* glsl */ `#include <color_fragment>
      float r = length(vStagePos.xz);
      float lit = 1.0 - smoothstep(uRing + 5.0, uRing + 17.0, r);
      diffuseColor.rgb = texture2D(uMarble, vStagePos.xz / ${MARBLE_PERIOD.toFixed(1)}).rgb * (0.1 + 0.9 * lit);
      // near the ring the marble is half mirror; further out it turns opaque black
      diffuseColor.a = mix(0.42, 1.0, smoothstep(uRing + 4.0, uRing + 16.0, r));
      `,
      )
      .replace(
        "#include <emissivemap_fragment>",
        /* glsl */ `#include <emissivemap_fragment>
      // far out, the unlit marble picks up the sky's horizon colour: no visible edge to the stage
      totalEmissiveRadiance += vec3(${HORIZON.join(", ")}) * smoothstep(uRing + 10.0, uRing + 45.0, r);
      `,
      )}`;
  };
  return material;
}

function sky(texture) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uSky: { value: texture },
      uFlash: { value: 0 },
      uFlashPos: { value: new THREE.Vector2() },
      uAmbient: { value: 0 },
    },
    vertexShader: /* glsl */ `
      varying vec3 vDir;
      void main() {
        vDir = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform sampler2D uSky;
      uniform float uFlash;
      uniform vec2 uFlashPos;
      uniform float uAmbient;
      varying vec3 vDir;
      void main() {
        vec3 d = normalize(vDir);
        // equirectangular lookup: longitude 0 faces +Z; the image's top row is the zenith
        vec2 sph = vec2(atan(d.x, d.z) / 6.2831853 + 0.5, 1.0 - acos(clamp(d.y, -1.0, 1.0)) / 3.14159265);
        vec4 tex = texture2D(uSky, sph);                 // rgb = sky colour, a = cloud density
        vec2 uv = d.xz / max(d.y, 0.05);                 // cloud plane seen from below
        float lit = uFlash * exp(-length(uv - uFlashPos) * 0.8) + uAmbient * (0.4 + 0.6 * tex.a);
        vec3 col = tex.rgb + vec3(0.95, 0.97, 1.0) * 1.5 * clamp(lit, 0.0, 1.5) * tex.a;
        gl_FragColor = vec4(col, 1.0);
      }
    `,
    side: THREE.BackSide,
    depthWrite: false,
  });
}

/** A soft wedge of light standing in for the volume a spot lights up. Unit height, apex on +Y. */
export function lightCone(color) {
  const material = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Vector3(...color) }, uStrength: { value: 1 } },
    vertexShader: /* glsl */ `
      varying float vAxial;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        vAxial = position.y + 0.5;                         // 0 at the floor end, 1 at the lamp
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalMatrix * normal;
        vView = -mv.xyz;
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform vec3 uColor;
      uniform float uStrength;
      varying float vAxial;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        float facing = abs(dot(normalize(vNormal), normalize(vView)));
        float a = pow(facing, 1.2) * pow(vAxial, 0.7) * (1.0 - vAxial * 0.75) * 0.16 * uStrength;
        gl_FragColor = vec4(uColor * a, a);
      }
    `,
    blending: THREE.CustomBlending,
    blendSrc: THREE.OneFactor,
    blendDst: THREE.OneFactor,
    blendEquation: THREE.AddEquation,
    depthWrite: false,
    transparent: true,
    side: THREE.DoubleSide,
  });
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 1, 1, 40, 1, true), material);
  mesh.frustumCulled = false;
  return mesh;
}

const UP = new THREE.Vector3(0, 1, 0);

/** Stretch a unit cone from `from` (apex) to `to` (base), `halfAngle` wide. */
function aimCone(mesh, from, to, halfAngle) {
  const length = from.distanceTo(to);
  mesh.position.copy(from).add(to).multiplyScalar(0.5);
  mesh.quaternion.setFromUnitVectors(UP, to.clone().sub(from).normalize());
  mesh.scale.set(length * Math.tan(halfAngle) * 0.92, length, length * Math.tan(halfAngle) * 0.92);
}

export async function buildStage(scene, renderer, { ringRadius, cloudHeight }) {
  const loader = new THREE.TextureLoader();
  const [marbleMap, skyMap] = await Promise.all([
    loader.loadAsync(asset("textures/marble.png")),
    loader.loadAsync(asset("textures/sky.png")),
  ]);
  marbleMap.wrapS = marbleMap.wrapT = THREE.RepeatWrapping;
  marbleMap.colorSpace = THREE.SRGBColorSpace;
  marbleMap.anisotropy = renderer.capabilities.getMaxAnisotropy();
  skyMap.colorSpace = THREE.SRGBColorSpace;
  skyMap.wrapS = THREE.RepeatWrapping;
  skyMap.generateMipmaps = false; // mip selection breaks where the lookup wraps around
  skyMap.minFilter = THREE.LinearFilter;

  const floorSize = 400;
  const mirror = new Reflector(new THREE.PlaneGeometry(floorSize, floorSize), {
    clipBias: 0.003,
    textureWidth: 1024,
    textureHeight: 1024,
    color: 0x5a5a66,
  });
  mirror.rotation.x = -Math.PI / 2;
  scene.add(mirror);

  const floor = new THREE.Mesh(new THREE.PlaneGeometry(floorSize, floorSize), marble(ringRadius, marbleMap));
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = 0.002;
  floor.receiveShadow = true;
  floor.renderOrder = 1;
  scene.add(floor);

  const envMap = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;

  const ring = new THREE.Mesh(
    new THREE.RingGeometry(ringRadius - 0.1, ringRadius + 0.1, 256),
    new THREE.MeshStandardMaterial({ color: 0xe8b84a, metalness: 1, roughness: 0.24, envMap, envMapIntensity: 0.9 }),
  );
  ring.rotation.x = -Math.PI / 2;
  ring.position.y = 0.012;
  scene.add(ring);

  const bulbs = new THREE.InstancedMesh(
    new THREE.SphereGeometry(0.058, 14, 10),
    new THREE.MeshBasicMaterial({ color: 0xffffff }),
    BULBS,
  );
  const place = new THREE.Object3D();
  const bulbColor = new THREE.Color();
  for (let i = 0; i < BULBS; i++) {
    const angle = (i / BULBS) * Math.PI * 2;
    place.position.set(ringRadius * Math.sin(angle), 0.075, ringRadius * Math.cos(angle));
    place.updateMatrix();
    bulbs.setMatrixAt(i, place.matrix);
    bulbs.setColorAt(i, bulbColor.setRGB(1, 0.74, 0.36));
  }
  bulbs.frustumCulled = false;
  scene.add(bulbs);

  const skyMaterial = sky(skyMap);
  const dome = new THREE.Mesh(new THREE.SphereGeometry(280, 48, 24), skyMaterial);
  dome.frustumCulled = false;
  dome.renderOrder = -1;
  scene.add(dome);

  scene.add(new THREE.HemisphereLight(0x2a2050, 0x050308, 0.22));
  const key = new THREE.SpotLight(0xffe4b8, 380, 70, 0.21, 0.55, 2);
  key.position.set(3.5, 13.5, 2.5);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.03;
  key.shadow.camera.near = 2;
  key.shadow.camera.far = 40;
  const rim = new THREE.SpotLight(0x9a86ff, 280, 70, 0.26, 0.6, 2);
  rim.position.set(-5, 12.5, -4);
  const keyCone = lightCone([1.0, 0.86, 0.62]);
  const rimCone = lightCone([0.62, 0.52, 1.0]);
  for (const object of [key, key.target, rim, rim.target, keyCone, rimCone]) scene.add(object);

  let ambient = 0;
  const focus = new THREE.Vector3();

  return {
    envMap,
    /** @param time seconds, @param target point the spots follow, @param flash 0..1, @param rng seeded random */
    update(dt, time, target, flash, flashFrom, rng) {
      focus.copy(target).y = 1.0;
      key.target.position.copy(focus);
      rim.target.position.copy(focus);
      aimCone(keyCone, key.position, focus, key.angle);
      aimCone(rimCone, rim.position, focus, rim.angle);
      keyCone.material.uniforms.uStrength.value = 1 + flash * 1.5;
      rimCone.material.uniforms.uStrength.value = 1 + flash * 0.8;

      ambient = Math.max(0, ambient - dt * 2.4);
      if (rng() < dt * 0.22) ambient = 0.3 + 0.7 * rng(); // distant lightning inside the clouds
      skyMaterial.uniforms.uFlash.value = flash * 0.9;
      skyMaterial.uniforms.uAmbient.value = ambient;
      if (flashFrom) skyMaterial.uniforms.uFlashPos.value.set(flashFrom.x / cloudHeight, flashFrom.z / cloudHeight);
      dome.position.copy(target).y = 0;

      for (let i = 0; i < BULBS; i++) {
        const phase = (i / BULBS) * Math.PI * 2 * COMETS - time * 4.6;
        const glow = 0.5 + 3.0 * Math.pow(0.5 + 0.5 * Math.cos(phase), 16);
        const level = glow * (1 + flash * 2.2);
        bulbs.setColorAt(i, bulbColor.setRGB(level, level * 0.74, level * 0.36));
      }
      bulbs.instanceColor.needsUpdate = true;
    },
    reset() {
      ambient = 0;
    },
  };
}
