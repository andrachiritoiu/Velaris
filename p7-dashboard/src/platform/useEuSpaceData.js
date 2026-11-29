import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'

// Fetches the two EU space-data sources independently. Each endpoint reports
// its own connected/unavailable status; a failed request stays null so the UI
// can say "unavailable" rather than showing a cached or invented payload.
export function useEuSpaceData() {
  const [data, setData] = useState({ copernicus: null, galileo: null })
  const [errors, setErrors] = useState({})
  const [state, setState] = useState('loading')
  const [error, setError] = useState('')
  const controllerRef = useRef(null)

  const load = useCallback(async (refresh = false) => {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setState((current) => (current === 'ready' || current === 'refreshing' ? 'refreshing' : 'loading'))
    setError('')

    const [copernicus, galileo] = await Promise.allSettled([
      api.spaceCopernicus(refresh, controller.signal),
      api.spaceGalileo(controller.signal),
    ])
    if (controller.signal.aborted) return

    const nextErrors = {}
    if (copernicus.status === 'rejected') nextErrors.copernicus = copernicus.reason?.message || 'Copernicus request failed'
    if (galileo.status === 'rejected') nextErrors.galileo = galileo.reason?.message || 'Galileo request failed'
    setData({
      copernicus: copernicus.status === 'fulfilled' ? copernicus.value : null,
      galileo: galileo.status === 'fulfilled' ? galileo.value : null,
    })
    setErrors(nextErrors)
    if (copernicus.status === 'rejected' && galileo.status === 'rejected') {
      setError(nextErrors.copernicus || nextErrors.galileo || 'EU space data is unavailable')
      setState('error')
    } else {
      setState('ready')
    }
  }, [])

  useEffect(() => {
    load(false)
    return () => controllerRef.current?.abort()
  }, [load])

  const refresh = useCallback(() => load(true), [load])
  return {
    copernicus: data.copernicus,
    galileo: data.galileo,
    errors,
    state,
    error,
    loading: state === 'loading',
    refreshing: state === 'refreshing',
    refresh,
  }
}
