import {
  AdditiveBlending, AgXToneMapping, BufferAttribute, BufferGeometry, CanvasTexture, Color, CylinderGeometry,
  DirectionalLight, FogExp2, Group, HemisphereLight, MathUtils, Mesh, MeshBasicMaterial, PerspectiveCamera, Points,
  PointsMaterial, Quaternion, SRGBColorSpace, Scene, Sprite, SpriteMaterial, Vector3, WebGLRenderer,
} from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'

export const PALETTE = {
  night: '#16115E', indigo: '#3730AA', ember: '#FF653F', gold: '#FFC85C',
}

// Scroll story keyframes, one per section: camera orbit around the island and how far the
// framing pushes the island to the right (+) or left (-) of the copy.
const SHOTS = [
  { angle: 0, radius: 15.5, height: 3.4, shift: 2.7 }, // hero: secure link, island right
  { angle: -24, radius: 11.5, height: 2.2, shift: -2.4 }, // incident: island left
  { angle: 48, radius: 12.5, height: 4.2, shift: 2.6 }, // recovery: camera orbits, island right
  { angle: 84, radius: 13.5, height: 4.2, shift: -2.3 }, // quantum: the keyed link, island left
  { angle: 140, radius: 21, height: 7.5, shift: 0 }, // proof: island recedes behind the table
  { angle: 190, radius: 24, height: 6.5, shift: 3.4 }, // close: island settles small and far, right
]

const smooth = (t) => t * t * (3 - 2 * t)
const band = (s, a, b) => MathUtils.clamp((s - a) / (b - a), 0, 1)

function glowSprite() {
  const size = 64
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d')
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  g.addColorStop(0, 'rgba(255,255,255,1)')
  g.addColorStop(0.35, 'rgba(255,255,255,0.55)')
  g.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, size, size)
  const texture = new CanvasTexture(canvas)
  texture.colorSpace = SRGBColorSpace
  return texture
}

export function webglAvailable() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

export class IslandScene {
  constructor(canvas, { onReady } = {}) {
    this.canvas = canvas
    this.stage = 0
    this.target = 0
    this.time = 0
    this.disposed = false

    this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    this.renderer.outputColorSpace = SRGBColorSpace
    this.renderer.toneMapping = AgXToneMapping
    this.renderer.toneMappingExposure = 1.15

    this.scene = new Scene()
    // Dusk haze in the ground colour, so far rocks fall back in value.
    this.scene.fog = new FogExp2(PALETTE.night, 0.032)
    this.camera = new PerspectiveCamera(34, 1, 0.1, 200)
    this.pivot = new Vector3(0, -0.2, 0)

    this.addLights()
    this.addLink()
    this.resize()

    new GLTFLoader().load('/landing/orbitalshield-island.glb', (gltf) => {
      if (this.disposed) return
      this.attachModel(gltf.scene)
      onReady?.()
    })

    this.clockStart = performance.now()
    this.last = this.clockStart
    this.frame = requestAnimationFrame(this.tick)
  }

  addLights() {
    // Two temperatures: a low ember sun on one flank, indigo dusk on the other.
    // The rock albedo is baked neutral grey-violet, so these two lights carry all of its colour.
    // Key and fill sit on opposite diagonals so every camera stop sees both a warm and a cool flank.
    const key = new DirectionalLight(PALETTE.ember, 4.6)
    key.position.set(8, 3.5, 6)
    const fill = new DirectionalLight('#4a42d6', 2.8)
    fill.position.set(-6, 1.5, -8)
    const rim = new DirectionalLight(PALETTE.gold, 0.9)
    rim.position.set(-2, 6, -8)
    const sky = new HemisphereLight(PALETTE.indigo, PALETTE.night, 0.35)
    this.scene.add(key, fill, rim, sky)

    // Light pool: a soft ember glow behind the island on the sun side, re-placed every frame.
    const size = 256
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = size
    const ctx = canvas.getContext('2d')
    const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
    g.addColorStop(0, 'rgba(255,101,63,0.55)')
    g.addColorStop(0.45, 'rgba(255,101,63,0.16)')
    g.addColorStop(1, 'rgba(255,101,63,0)')
    ctx.fillStyle = g
    ctx.fillRect(0, 0, size, size)
    const map = new CanvasTexture(canvas)
    map.colorSpace = SRGBColorSpace
    this.pool = new Sprite(new SpriteMaterial({ map, transparent: true, depthWrite: false, fog: false, opacity: 0.9 }))
    this.pool.scale.setScalar(16)
    this.pool.renderOrder = -1
    this.scene.add(this.pool)
  }

  addLink() {
    // A bright core and a soft sheath; both are unit cylinders stretched between endpoints each frame.
    const geometry = new CylinderGeometry(1, 1, 1, 12, 1, true)
    this.beamCore = new Mesh(geometry, new MeshBasicMaterial({
      color: PALETTE.gold, transparent: true, blending: AdditiveBlending, depthWrite: false,
    }))
    this.beamGlow = new Mesh(geometry, new MeshBasicMaterial({
      color: PALETTE.ember, transparent: true, opacity: 0.2, blending: AdditiveBlending, depthWrite: false,
    }))
    this.scene.add(this.beamGlow, this.beamCore)

    const count = 90
    this.bitPhase = Float32Array.from({ length: count }, (_, i) => i / count + Math.random() * 0.01)
    this.bitJitter = Float32Array.from({ length: count * 3 }, () => (Math.random() - 0.5) * 0.12)
    const positions = new Float32Array(count * 3)
    const colors = new Float32Array(count * 3)
    const gold = new Color(PALETTE.gold)
    const ember = new Color(PALETTE.ember)
    for (let i = 0; i < count; i += 1) {
      const c = i % 5 === 0 ? ember : gold
      colors.set([c.r, c.g, c.b], i * 3)
    }
    const geometryBits = new BufferGeometry()
    geometryBits.setAttribute('position', new BufferAttribute(positions, 3))
    geometryBits.setAttribute('color', new BufferAttribute(colors, 3))
    this.bits = new Points(geometryBits, new PointsMaterial({
      size: 0.16, map: glowSprite(), vertexColors: true, transparent: true, opacity: 0,
      blending: AdditiveBlending, depthWrite: false, sizeAttenuation: true,
    }))
    this.scene.add(this.bits)
  }

  attachModel(root) {
    this.world = new Group()
    this.island = new Group()
    this.debris = []
    const children = [...root.children]
    for (const child of children) {
      if (child.name === 'SatA') this.satA = child
      else if (child.name === 'SatB') this.satB = child
      else if (child.name.startsWith('Debris')) {
        // Rocks on the copy side are pushed behind the island so they never sit under text.
        const base = child.position.clone()
        if (base.x < -2) base.add(new Vector3(0.6, 0.4, -3.2))
        this.debris.push({ node: child, base, seed: Math.random() * 10 })
      }
      else this.island.add(child)
    }
    this.world.add(this.island, ...this.debris.map((item) => item.node))
    if (this.satA) this.world.add(this.satA)
    if (this.satB) this.world.add(this.satB)
    this.scene.add(this.world)

    this.feed = this.world.getObjectByName('FeedHorn')
    this.antennaA = this.satA?.getObjectByName('SatA_Ant')
    this.antennaB = this.satB?.getObjectByName('SatB_Ant')

    // SatA's status light gets its own material so it can go dark without dimming the ground station.
    const led = this.satA?.getObjectByName('SatA_LED')
    if (led) {
      led.material = led.material.clone()
      this.ledA = led.material
    }
    for (const sat of [this.satA, this.satB]) sat?.scale.setScalar(1.15)

    this.satAHome = new Vector3(2.2, 2.6, 1.6)
    this.satALost = new Vector3(6.8, 6.2, 5.5)
    this.satBAway = new Vector3(7.5, 6.5, -9)
    this.satBHome = new Vector3(3.0, 2.4, -1.7)
    this.ready = true
  }

  snap() {
    this.stage = this.target
  }

  setStage(value) {
    this.target = MathUtils.clamp(value, 0, SHOTS.length - 1)
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.canvas
    if (!width || !height) return
    this.renderer.setSize(width, height, false)
    this.camera.aspect = width / height
    this.camera.updateProjectionMatrix()
  }

  shot(s) {
    const i = Math.min(Math.floor(s), SHOTS.length - 2)
    const t = smooth(MathUtils.clamp(s - i, 0, 1))
    const a = SHOTS[i]
    const b = SHOTS[i + 1]
    const mix = (key) => MathUtils.lerp(a[key], b[key], t)
    return { angle: mix('angle'), radius: mix('radius'), height: mix('height'), shift: mix('shift') }
  }

  placeCamera(s, time) {
    const { angle, radius, height, shift } = this.shot(s)
    const theta = MathUtils.degToRad(angle) + Math.sin(time * 0.12) * 0.03
    this.camera.position.set(
      this.pivot.x + Math.sin(theta) * radius,
      this.pivot.y + height,
      this.pivot.z + Math.cos(theta) * radius,
    )
    // Offset the look-at point sideways so the island sits beside the copy rather than under it.
    const forward = this.pivot.clone().sub(this.camera.position).normalize()
    const right = new Vector3().crossVectors(forward, this.camera.up).normalize()
    const narrow = this.camera.aspect < 1.1 ? 0.25 : 1
    const look = this.pivot.clone().addScaledVector(right, -shift * narrow * (radius / 12.5))
    this.camera.lookAt(look)
    // The light pool sits behind the island, toward the sun side.
    this.pool?.position.copy(this.pivot).addScaledVector(forward, 7).addScaledVector(right, 1.5).setY(this.pivot.y + 0.6)
  }

  stretch(mesh, from, to, radius) {
    const direction = to.clone().sub(from)
    const length = direction.length()
    mesh.position.copy(from).addScaledVector(direction, 0.5)
    mesh.quaternion.copy(new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), direction.normalize()))
    mesh.scale.set(radius, length, radius)
  }

  animate(s, time) {
    if (!this.ready) return
    // Close: the drift slows to a rest.
    const rest = 1 - 0.75 * smooth(band(s, 4.3, 5))
    this.island.position.y = Math.sin(time * 0.55) * 0.07 * rest
    this.island.rotation.y = time * 0.025
    for (const { node, base, seed } of this.debris) {
      node.position.set(base.x, base.y + Math.sin(time * 0.4 + seed) * 0.18 * rest, base.z)
      node.rotation.x += 0.0012
      node.rotation.y += 0.0009
    }

    // Incident: SatA loses power and drifts off; Recovery: SatB moves in and takes the link.
    const lost = smooth(band(s, 0.7, 1.7))
    if (this.satA) {
      this.satA.position.lerpVectors(this.satAHome, this.satALost, lost)
      this.satA.position.y += Math.sin(time * 0.5) * 0.08
      this.satA.rotation.set(lost * 1.9 + 0.2, time * 0.05 + lost * 2.4, lost * 1.2 - 0.3)
    }
    if (this.ledA) this.ledA.emissiveIntensity = lost > 0.2 ? 0 : 6 * (0.6 + 0.4 * Math.sin(time * 4))
    const arrive = smooth(band(s, 1.4, 2.35))
    if (this.satB) {
      this.satB.position.lerpVectors(this.satBAway, this.satBHome, arrive)
      this.satB.position.y += Math.sin(time * 0.45 + 1) * 0.08
      this.satB.rotation.set(-0.15, -0.6 + time * 0.04, 0.25)
    }

    this.island.updateMatrixWorld(true)
    this.satA?.updateMatrixWorld(true)
    this.satB?.updateMatrixWorld(true)
    const ground = this.feed ? this.feed.getWorldPosition(new Vector3()) : this.pivot
    const toA = this.antennaA?.getWorldPosition(new Vector3())
    const toB = this.antennaB?.getWorldPosition(new Vector3())

    // Beam to SatA flickers out during the incident; beam to SatB fades in once it is in place.
    const flicker = s > 0.5 && s < 1 ? (Math.sin(time * 41) * Math.sin(time * 13.7) > -0.1 ? 1 : 0.15) : 1
    const onA = (1 - band(s, 0.55, 1.0)) * flicker
    const onB = band(s, 2.15, 2.55)
    const toward = onB > 0 ? toB : toA
    const strength = onB > 0 ? onB : onA
    const keyed = band(s, 2.6, 3.0) * (1 - band(s, 3.9, 4.4))
    if (toward) {
      this.stretch(this.beamCore, ground, toward, 0.022)
      this.stretch(this.beamGlow, ground, toward, 0.085)
    }
    this.beamCore.material.opacity = strength * (1 - keyed * 0.75)
    this.beamGlow.material.opacity = strength * 0.22 * (0.85 + 0.15 * Math.sin(time * 3))

    // Key bits: emulated QKD key material streaming from satellite to dish.
    const positions = this.bits.geometry.attributes.position
    if (toB) {
      for (let i = 0; i < this.bitPhase.length; i += 1) {
        const p = (this.bitPhase[i] + time * 0.22) % 1
        positions.setXYZ(
          i,
          MathUtils.lerp(toB.x, ground.x, p) + this.bitJitter[i * 3],
          MathUtils.lerp(toB.y, ground.y, p) + this.bitJitter[i * 3 + 1],
          MathUtils.lerp(toB.z, ground.z, p) + this.bitJitter[i * 3 + 2],
        )
      }
      positions.needsUpdate = true
    }
    this.bits.material.opacity = keyed
    // The light pool steps back while the benchmark table holds the screen.
    if (this.pool) this.pool.material.opacity = 0.9 * (1 - band(s, 3.4, 3.8) * (1 - band(s, 4.4, 4.8)))
  }

  tick = (now) => {
    if (this.disposed) return
    const dt = Math.min((now - this.last) / 1000, 0.05)
    this.last = now
    this.time = (now - this.clockStart) / 1000
    this.stage += (this.target - this.stage) * (1 - Math.exp(-dt * 5))
    this.placeCamera(this.stage, this.time)
    this.animate(this.stage, this.time)
    this.renderer.render(this.scene, this.camera)
    this.frame = requestAnimationFrame(this.tick)
  }

  dispose() {
    this.disposed = true
    cancelAnimationFrame(this.frame)
    this.scene.traverse((node) => {
      node.geometry?.dispose()
      const materials = Array.isArray(node.material) ? node.material : [node.material]
      for (const material of materials) {
        material?.map?.dispose()
        material?.dispose()
      }
    })
    this.renderer.dispose()
  }
}
