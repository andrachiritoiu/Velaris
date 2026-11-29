import { useEffect, useRef, useState } from 'react'
import { createGlobe } from '../globe/createGlobe.js'
import '../globe/globe.css'

const layerOptions = [
  ['orbits', 'Orbits', 'Show orbital paths'],
  ['labels', 'Labels', 'Show device labels'],
  ['grid', 'Grid', 'Show geographic grid'],
]

export function SpaceMap(props) {
  const { nodes = [], selectedId, selectedLink, selectedProgramme } = props
  const surface = useRef(null)
  const labelLayer = useRef(null)
  const engine = useRef(null)
  const [failed, setFailed] = useState(false)
  const [layers, setLayers] = useState({ orbits: true, labels: true, grid: false, modelSlots: false, galileo: true, copernicus: true })
  const modelSlots = nodes.some((node) => node.modelPosition?.orbit === 'GEO')
  const euLayers = [
    ...(props.overlays?.galileo?.length ? [['galileo', 'Galileo', 'Show Galileo timing sites: green verified, amber degraded, red unknown']] : []),
    ...(props.overlays?.copernicus ? [['copernicus', 'Copernicus', 'Show Copernicus scene footprint (violet)']] : []),
  ]

  useEffect(() => {
    let globe
    try {
      globe = createGlobe(surface.current, labelLayer.current)
    } catch {
      setFailed(true)
      return
    }
    engine.current = globe
    return () => {
      engine.current = null
      globe.dispose()
    }
  }, [])

  useEffect(() => engine.current?.update(props), [props])
  useEffect(() => engine.current?.setToggles(layers), [layers])

  return (
    <div className="globe-viewport">
      <div
        ref={surface}
        className="globe-canvas"
        tabIndex={failed ? undefined : 0}
        role="region"
        aria-label="Network globe. Drag or use arrow keys to rotate. Use plus and minus to zoom."
      />
      <div ref={labelLayer} className="globe-label-layer" aria-hidden="true" />
      {failed ? (
        <div className="globe-fallback">
          <p>WebGL is unavailable. Use the device and connection lists, or switch to Graph.</p>
        </div>
      ) : (
        <div className="globe-controls">
          <div className="globe-control-group" role="group" aria-label="Globe camera">
            <button type="button" aria-label="Zoom in" title="Zoom in" onClick={() => engine.current?.zoom(0.85)}>+</button>
            <button type="button" aria-label="Zoom out" title="Zoom out" onClick={() => engine.current?.zoom(1.17)}>−</button>
            <button type="button" aria-label="Reset globe view" title="Reset globe view" onClick={() => engine.current?.reset()}>Reset</button>
            <button type="button" aria-label="Focus selection" title="Focus selection" disabled={!selectedId && !selectedLink && !selectedProgramme} onClick={() => engine.current?.focus()}>Focus</button>
          </div>
          <div className="globe-control-group" role="group" aria-label="Globe layers">
            {layerOptions.map(([value, text, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={layers[value]}
                aria-label={label}
                title={label}
                onClick={() => setLayers((current) => ({ ...current, [value]: !current[value] }))}
              >
                {text}
              </button>
            ))}
            {euLayers.map(([value, text, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={layers[value]}
                aria-label={label}
                title={label}
                onClick={() => setLayers((current) => ({ ...current, [value]: !current[value] }))}
              >
                {text}
              </button>
            ))}
            {modelSlots && (
              <button type="button" aria-pressed={layers.modelSlots} title="Use the demo model’s GEO slots"
                onClick={() => setLayers((current) => ({ ...current, modelSlots: !current.modelSlots }))}>
                Model slots
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
