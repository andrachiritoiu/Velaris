import * as THREE from 'three'

export function createEarth(scene, maxAnisotropy, invalidate) {
  const surfaceMaterial = new THREE.MeshLambertMaterial({ color: '#293e53', emissive: '#293f53', emissiveIntensity: 0.24 })
  const earth = new THREE.Mesh(new THREE.SphereGeometry(1, 64, 40), surfaceMaterial)
  scene.add(earth)
  let disposed = false
  const texture = new THREE.TextureLoader().load('/earth/earth.jpg', (image) => {
    if (disposed) return
    image.colorSpace = THREE.SRGBColorSpace
    image.anisotropy = Math.min(4, maxAnisotropy)
    surfaceMaterial.map = image
    surfaceMaterial.color.set('#e2e8ed')
    surfaceMaterial.needsUpdate = true
    invalidate()
  })

  const fill = new THREE.HemisphereLight('#e6edf3', '#a3afbc', 1.36)
  const soft = new THREE.AmbientLight('#dce6ee', 0.56)
  const key = new THREE.DirectionalLight('#fff3e5', 1.05)
  key.position.set(3, 4.5, 3)
  scene.add(fill, soft, key)

  const atmosphere = new THREE.Mesh(
    new THREE.SphereGeometry(1.022, 48, 28),
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      vertexShader: `
        varying vec3 vNormal;
        varying vec3 viewRay;
        void main() {
          vec4 eye = modelViewMatrix * vec4(position, 1.0);
          vNormal = normalize(normalMatrix * normal);
          viewRay = -eye.xyz;
          gl_Position = projectionMatrix * eye;
        }`,
      fragmentShader: `
        varying vec3 vNormal;
        varying vec3 viewRay;
        void main() {
          float facing = max(0.0, dot(normalize(vNormal), normalize(viewRay)));
          float rim = smoothstep(0.0, 0.12, facing) * pow(1.0 - facing, 4.0);
          gl_FragColor = vec4(0.38, 0.55, 0.73, 0.42 * rim);
        }`,
    }),
  )
  scene.add(atmosphere)

  const radius = 1.003
  const graticule = new THREE.Group()
  const gridMaterial = new THREE.LineBasicMaterial({ color: '#93afc8', opacity: 0.24, transparent: true, depthWrite: false })
  const ring = (pointAt) => new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(Array.from({ length: 96 }, (_, index) => pointAt(index / 96 * Math.PI * 2))),
    gridMaterial,
  )
  for (let lat = -60; lat <= 60; lat += 30) {
    const tilt = THREE.MathUtils.degToRad(lat)
    graticule.add(ring((angle) => new THREE.Vector3(
      Math.cos(angle) * Math.cos(tilt) * radius,
      Math.sin(tilt) * radius,
      Math.sin(angle) * Math.cos(tilt) * radius,
    )))
  }
  for (let lon = 0; lon < 180; lon += 30) {
    const tilt = THREE.MathUtils.degToRad(lon)
    graticule.add(ring((angle) => new THREE.Vector3(
      Math.cos(angle) * Math.cos(tilt) * radius,
      Math.sin(angle) * radius,
      Math.cos(angle) * Math.sin(tilt) * radius,
    )))
  }
  graticule.visible = false
  scene.add(graticule)

  return {
    grid: graticule,
    dispose() {
      disposed = true
      earth.geometry.dispose()
      surfaceMaterial.dispose()
      texture.dispose()
      atmosphere.geometry.dispose()
      atmosphere.material.dispose()
      for (const child of graticule.children) child.geometry.dispose()
      gridMaterial.dispose()
    },
  }
}
