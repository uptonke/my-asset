import * as T from './vendor/three.module.min.js';

// Retain both colour and depth. Moving hands and feet can pass behind the actual
// furniture. A camera, viewport or quality change invalidates the entire image.
export function backdrop(renderer, scene, camera) {
  const target = new T.WebGLRenderTarget(1, 1, {
    samples: 4,
    depthTexture: new T.DepthTexture(1, 1),
    minFilter: T.NearestFilter,
    magFilter: T.NearestFilter,
  });
  const base = new T.Mesh(
    new T.BoxGeometry(),
    new T.ShaderMaterial({
      uniforms: { colors: { value: target.texture }, depths: { value: target.depthTexture } },
      vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      fragmentShader: `
      uniform sampler2D colors;
      uniform sampler2D depths;
      void main() {
        ivec2 p=ivec2(gl_FragCoord.xy);
        gl_FragDepth=texelFetch(depths,p,0).x;
        gl_FragColor=texelFetch(colors,p,0);
        // The canvas composites premultiplied sRGB, the cache contains linear samples.
        if (gl_FragColor.a>0.) gl_FragColor.rgb/=gl_FragColor.a;
        #include <colorspace_fragment>
        gl_FragColor.rgb*=gl_FragColor.a;
      }`,
    })
  );
  base.frustumCulled = false;
  base.renderOrder = -10;
  base.layers.set(1);
  scene.add(base);
  const size = new T.Vector2();
  const previous = new T.Matrix4();
  const current = new T.Matrix4();
  let stale = true,
    geometry;
  function render() {
    renderer.getDrawingBufferSize(size);
    current.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    if (stale || !current.equals(previous)) {
      // Rasterize the cached colour/depth only over the projected office.
      // Include the plinth shadow and a margin for multisampled edge pixels.
      // All static instances are baked before the first frame.
      // Recompute bounds over visible static Layer 0 meshes whenever the cache refreshes
      // so floor elevation shifts and toggling the Taipei CBD keep the quad tightly fitted.
      const bounds = new T.Box3();
      for (const mesh of scene.children) {
        if (mesh.visible && mesh.isInstancedMesh && mesh.layers.isEnabled(0)) bounds.expandByObject(mesh);
      }
      bounds.expandByScalar(0.2);
      bounds.getSize(base.scale);
      bounds.getCenter(base.position);
      stale = false;
      previous.copy(current);
      camera.layers.set(0);
      target.setSize(size.x, size.y);
      renderer.setRenderTarget(target);
      renderer.render(scene, camera);
      geometry = { ...renderer.info.render };
      renderer.setRenderTarget(null);
    }
    camera.layers.set(1);
    renderer.render(scene, camera);
    return geometry;
  }
  function dispose() {
    base.geometry.dispose();
    base.material.dispose();
    target.dispose();
  }
  return {
    render,
    dispose,
    invalidate() {
      stale = true;
    },
  };
}
