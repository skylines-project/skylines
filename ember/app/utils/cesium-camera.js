/* globals Cesium */

import olcsCore from 'olcs/core';

// Stop tilting before the camera gets down to the ground.
const MAX_PITCH = -10;

function distanceToCenter({ camera }, target) {
  return target ? Cesium.Cartesian3.distance(camera.positionWC, target) : camera.positionCartographic.height;
}

/** Turn and tilt the camera around the point in the center of the screen, by the given number of degrees. */
export function orbit(scene, heading, pitch) {
  let { camera } = scene;
  let { Cartesian3, Matrix4, Transforms } = Cesium;
  let { toRadians, clamp, PI_OVER_TWO } = Cesium.Math;
  let limitPitch = value => clamp(value + toRadians(pitch), -PI_OVER_TWO, toRadians(MAX_PITCH));

  let target = olcsCore.pickCenterPoint(scene);
  if (target) {
    // Work relative to the target, where "up" differs from "up" at the camera when zoomed out.
    camera.lookAtTransform(Transforms.eastNorthUpToFixedFrame(target));
    camera.rotate(Cartesian3.UNIT_Z, toRadians(heading));
    let currentPitch = -Math.asin(camera.position.z / Cartesian3.magnitude(camera.position));
    camera.rotate(camera.right, currentPitch - limitPitch(currentPitch));
    camera.lookAtTransform(Matrix4.IDENTITY);
  } else {
    let orientation = { heading: camera.heading + toRadians(heading), pitch: limitPitch(camera.pitch), roll: 0 };
    camera.setView({ orientation });
  }
}

/** Move the camera across the globe, by fractions of its height. */
export function pan({ camera }, right, forward) {
  let { Cartesian3 } = Cesium;
  let position = camera.positionWC;
  let angle = camera.positionCartographic.height / Cartesian3.magnitude(position);

  // `camera.moveForward()` follows the view direction, i.e. it zooms when looking down,
  // so turn the camera around the center of the globe instead.
  if (forward) {
    camera.rotate(camera.right, forward * angle);
  } else {
    let forwardAxis = Cartesian3.cross(position, camera.right, new Cartesian3());
    camera.rotate(forwardAxis, -right * angle);
  }
}

/** Move towards the center of the screen, by a fraction of the distance to it. */
export function zoom(scene, fraction) {
  scene.camera.zoomIn(fraction * distanceToCenter(scene, olcsCore.pickCenterPoint(scene)));
}

/** Look straight down at the center of the screen, with north at the top. */
export function resetView(scene) {
  let { camera } = scene;
  let pitch = -Cesium.Math.PI_OVER_TWO;

  let target = olcsCore.pickCenterPoint(scene);
  if (target) {
    camera.lookAt(target, new Cesium.HeadingPitchRange(0, pitch, distanceToCenter(scene, target)));
    camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
  } else {
    camera.setView({ orientation: { heading: 0, pitch, roll: 0 } });
  }
}
