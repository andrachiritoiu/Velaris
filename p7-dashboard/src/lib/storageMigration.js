// One-time move of browser data saved under the previous key prefix to `velaris.*`,
// so an open run, view choice and job history survive the rename.
const OLD_PREFIX = 'orbitalshield.'
const NEW_PREFIX = 'velaris.'

export function migrateStoredKeys(storages = [window.localStorage, window.sessionStorage]) {
  for (const storage of storages) {
    try {
      const oldKeys = []
      for (let index = 0; index < storage.length; index += 1) {
        const key = storage.key(index)
        if (key && key.startsWith(OLD_PREFIX)) oldKeys.push(key)
      }
      for (const key of oldKeys) {
        const next = NEW_PREFIX + key.slice(OLD_PREFIX.length)
        if (storage.getItem(next) === null) storage.setItem(next, storage.getItem(key))
        storage.removeItem(key)
      }
    } catch {
      /* storage can be unavailable (private mode, blocked cookies); nothing to migrate */
    }
  }
}
