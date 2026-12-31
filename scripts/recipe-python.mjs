import {spawnSync} from 'node:child_process'

// The Windows embeddable distribution provides python.exe, without python3.
const python = process.env.PYTHON || (process.platform === 'win32' ? 'python.exe' : 'python3')
const result = spawnSync(python, ['-I', '-B', ...process.argv.slice(2)], {stdio: 'inherit'})
if (result.error) throw result.error
process.exitCode = result.status ?? 1
