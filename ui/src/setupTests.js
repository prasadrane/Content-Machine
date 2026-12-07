import '@testing-library/jest-dom/vitest'
import { configure } from '@testing-library/react'
import { afterEach } from 'vitest'

// findBy*/waitFor default to 1 s. Under a full parallel run on a busy CI
// runner a correct render can take longer, which failed random tests.
configure({ asyncUtilTimeout: 5000 })

afterEach(() => { window.history.replaceState(null, '', '/') })
