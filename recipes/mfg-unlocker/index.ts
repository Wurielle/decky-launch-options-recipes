import type { LaunchOption, Recipe } from '../shared/types.js'
import { remoteScript } from '../shared/remote-script.js'

const install = remoteScript('mfg-unlocker', 'install')
const uninstall = remoteScript('mfg-unlocker', 'uninstall')

// Inspect the final configuration after core (0) and nightly (-1).
// Remove the plugin before the core can remove its configuration.
const actions = [
    {id: 'none', name: 'None', command: '', priority: -2},
    {id: 'install', name: 'Install/Update', command: install, priority: -2},
    {id: 'uninstall', name: 'Uninstall', command: uninstall, priority: 1},
] as const

const valueId = 'optiscaler-framegen-mfg-unlocker'
const launchOptions: LaunchOption[] = actions.map((action): LaunchOption => ({
    id: `${valueId}-${action.id}`,
    group: 'DLOR OptiScaler',
    name: 'OptiScaler FrameGen MFG Unlocker',
    on: action.command,
    off: '',
    enableGlobally: false,
    priority: action.priority,
    valueId,
    valueName: action.name,
    ...(action.id === 'none' ? {fallbackValue: true} : {}),
}))

const recipe = {
    id: 'mfg-unlocker',
    name: 'MFG Unlocker',
    environments: ['windows', 'linux', 'decky'],
    launchOptions,
} satisfies Recipe

export default recipe
