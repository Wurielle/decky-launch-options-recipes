import type { LaunchOption, Recipe } from '../shared/types.js'
import { remoteScript } from '../shared/remote-script.js'

const updateNightly = remoteScript('optiscaler', 'update-nightly')

type OptiScalerDropdownValue = {
    id: string
    name: string
    value: string | number | boolean
}

type OptiScalerVersion = '0.9' | '10'

const legacyNukems = {id: 'nukems', name: 'Nukem FG', value: 'nukems'}

const upscalerValues = (version: OptiScalerVersion, values: readonly OptiScalerDropdownValue[]) => values.map(value => ({
    ...value,
    value: version === '0.9' && value.value === 'ffx' ? 'fsr31'
        : version === '0.9' && value.value === 'ffx_12' ? 'fsr31_12' : value.value,
}))

const optiScalerGroup = 'OptiScaler'
const optiScalerEnv = (option: string, value: string | number | boolean) => `OptiScaler_${option}="${value}"`

const optiScalerDropdown = (
    idPrefix: string,
    name: string,
    valueId: string,
    option: string,
    values: readonly OptiScalerDropdownValue[],
): LaunchOption[] => [
    {id: 'none', name: 'None', value: null},
    ...values,
].map((value): LaunchOption => ({
    id: `${idPrefix}-${value.id}`,
    group: optiScalerGroup,
    name,
    on: value.value === null ? '' : optiScalerEnv(option, value.value),
    off: '',
    enableGlobally: false,
    valueId,
    valueName: value.name,
    ...(value.value === null ? {fallbackValue: true} : {}),
}))

const menuShortcutKeyValues = [
    {
        id: 'auto',
        name: 'Auto',
        value: 'auto',
    },
    {
        id: 'insert',
        name: 'Insert',
        value: '0x2D',
    },
    {
        id: 'volume-down',
        name: 'Volume Down',
        value: '0xAE',
    },
    {
        id: 'volume-up',
        name: 'Volume Up',
        value: '0xAF',
    },
    {
        id: 'previous-track',
        name: 'Previous Track',
        value: '0xB1',
    },
    {
        id: 'play-pause',
        name: 'Play/Pause',
        value: '0xB3',
    },
    {
        id: 'next-track',
        name: 'Next Track',
        value: '0xB0',
    },
    {
        id: 'escape',
        name: 'Escape',
        value: '0x1B',
    },
    {
        id: 'tab',
        name: 'Tab',
        value: '0x09',
    },
    {
        id: 'enter',
        name: 'Enter',
        value: '0x0D',
    },
] as const

const frameGenInputValues = [
    {
        id: 'auto',
        name: 'Auto',
        value: 'auto',
    },
    {
        id: 'nofg',
        name: 'No Frame Generation',
        value: 'nofg',
    },
    {
        id: 'dlssg',
        name: 'DLSSG via Streamline',
        value: 'dlssg',
    },
    {
        id: 'nvngxfg',
        name: 'Nvngx DLSSG',
        value: 'nvngxfg',
    },
    {
        id: 'fsrfg',
        name: 'FSR 3.1 FG',
        value: 'fsrfg',
    },
    {
        id: 'upscaler',
        name: 'OptiFG (Upscaler)',
        value: 'upscaler',
    },
    {
        id: 'fsrfg30',
        name: 'FSR 3.0 FG',
        value: 'fsrfg30',
    },
    {
        id: 'xefg',
        name: 'XeFG',
        value: 'xefg',
    },
] as const

const frameGenOutputValues = [
    {
        id: 'auto',
        name: 'Auto',
        value: 'auto',
    },
    {
        id: 'nofg',
        name: 'No Frame Generation',
        value: 'nofg',
    },
    {
        id: 'fsrfg',
        name: 'FSR FG',
        value: 'fsrfg',
    },
    {
        id: 'xefg',
        name: 'XeFG',
        value: 'xefg',
    },
    {
        id: 'dlssg',
        name: 'DLSSG',
        value: 'dlssg',
    },
    {
        id: 'reprojection',
        name: 'Reprojection',
        value: 'reprojection',
    },
] as const

const framerateLimitValues = [
    30,
    40,
    45,
    60,
    72,
    82,
    90,
    120,
    144,
    165,
    180,
    240,
    360,
    480,
] as const

const dx11UpscalerValues = [
    {
        id: 'auto',
        name: 'Auto',
        value: 'auto',
    },
    {
        id: 'fsr22',
        name: 'FSR 2.2 (native)',
        value: 'fsr22',
    },
    {
        id: 'fsr31',
        name: 'FSR 3.1 (native)',
        value: 'fsr31',
    },
    {
        id: 'xess',
        name: 'XeSS (native, Arc only)',
        value: 'xess',
    },
    {
        id: 'xess12',
        name: 'XeSS (DX11on12)',
        value: 'xess_12',
    },
    {
        id: 'fsr21-12',
        name: 'FSR 2.1 (DX11on12)',
        value: 'fsr21_12',
    },
    {
        id: 'fsr22-12',
        name: 'FSR 2.2 (DX11on12)',
        value: 'fsr22_12',
    },
    {
        id: 'ffx-12',
        name: 'FidelityFX / FSR4',
        value: 'ffx_12',
    },
    {
        id: 'dlss',
        name: 'DLSS',
        value: 'dlss',
    },
] as const

const dx12UpscalerValues = [
    {
        id: 'auto',
        name: 'Auto',
        value: 'auto',
    },
    {
        id: 'xess',
        name: 'XeSS',
        value: 'xess',
    },
    {
        id: 'fsr21',
        name: 'FSR 2.1',
        value: 'fsr21',
    },
    {
        id: 'fsr22',
        name: 'FSR 2.2',
        value: 'fsr22',
    },
    {
        id: 'ffx',
        name: 'FidelityFX / FSR4',
        value: 'ffx',
    },
    {
        id: 'dlss',
        name: 'DLSS',
        value: 'dlss',
    },
] as const

const vulkanUpscalerValues = [
    {
        id: 'auto',
        name: 'Auto',
        value: 'auto',
    },
    {
        id: 'fsr21',
        name: 'FSR 2.1 (native)',
        value: 'fsr21',
    },
    {
        id: 'fsr22',
        name: 'FSR 2.2 (native)',
        value: 'fsr22',
    },
    {
        id: 'ffx',
        name: 'FidelityFX',
        value: 'ffx',
    },
    {
        id: 'xess',
        name: 'XeSS (native)',
        value: 'xess',
    },
    {
        id: 'fsr21-12',
        name: 'FSR 2.1 (VKon12)',
        value: 'fsr21_12',
    },
    {
        id: 'ffx-12',
        name: 'FidelityFX / FSR4',
        value: 'ffx_12',
    },
    {
        id: 'dlss',
        name: 'DLSS',
        value: 'dlss',
    },
] as const

const fsr4PresetValues = [
    {id: 'auto', name: 'Auto', value: 'auto'},
    {id: '0', name: 'Native AA', value: 0},
    {id: '1', name: 'Ultra Quality / Quality', value: 1},
    {id: '2', name: 'Balanced', value: 2},
    {id: '3', name: 'Performance', value: 3},
    {id: '4', name: 'DRS', value: 4},
    {id: '5', name: 'Ultra Performance', value: 5},
] as const

// Legacy fgmod normalizes V-Sync only in its unprefixed Section_Key path.
const vsyncValues = [
    {id: 'none', name: 'None', value: null, override: null},
    {id: 'auto', name: 'Auto', value: 'auto', override: 'auto'},
    {id: 'on', name: 'On', value: true, override: true},
    {id: 'off', name: 'Off', value: false, override: true},
] as const

const vsyncOptions = (version: OptiScalerVersion): LaunchOption[] => vsyncValues.map((value): LaunchOption => ({
    id: `optiscaler-vsync-${value.id}`,
    group: optiScalerGroup,
    name: 'OptiScaler VSync',
    on: value.value === null ? '' : version === '0.9'
        ? `VSync_OverrideVsync="${value.override}" VSync_ForceVsync="${value.value}"`
        : [
            optiScalerEnv('VSync_OverrideVsync', value.override),
            optiScalerEnv('VSync_ForceVsync', value.value),
            // DXVK and vkd3d-proton bypass ForceVsync on the Vulkan route.
            optiScalerEnv('VSync_VsyncThroughVulkan', value.value === 'auto' ? 'auto' : false),
        ].join(' '),
    off: '',
    enableGlobally: false,
    valueId: 'optiscaler-vsync',
    valueName: value.name,
    ...(value.value === null ? {fallbackValue: true} : {}),
}))

const booleanValues = [
    {id: 'auto', name: 'Auto', value: 'auto'},
    {id: 'on', name: 'On', value: true},
    {id: 'off', name: 'Off', value: false},
] as const

// Counts exclude the original frame; documented multipliers remain capability-dependent.
const mfgOptions = (version: OptiScalerVersion): LaunchOption[] => ([['xefg', 'XeFG'], ['dlssg', 'DLSSG']] as const).flatMap(([engine, section]) => {
    const prefix = `optiscaler-framegen-${engine}`
    // Only the DLOR nightly supports the MFG Unlocker add-on.
    const counts = Array.from({length: version === '10' ? 5 : 3}, (_, index) => ({
        id: `${index + 1}`, name: `${index + 2}×`, value: index + 1,
    }))
    return [
        ...optiScalerDropdown(
            `${prefix}-mfg-multiplier`, `OptiScaler FrameGen ${section} MFG Multiplier`, `${prefix}-mfg-multiplier`,
            `${section}_InterpolationCount`,
            [{id: 'auto', name: 'Auto', value: 'auto'}, ...counts],
        ),
        ...optiScalerDropdown(
            `${prefix}-dynamic-mfg-target-fps`, `OptiScaler FrameGen ${section} Dynamic MFG Target FPS`, `${prefix}-dynamic-mfg-target-fps`,
            `${section}_FramerateTargetDMFG`,
            [
                {id: 'auto', name: 'Auto', value: 'auto'},
                ...(engine === 'dlssg' ? [{id: '0', name: 'Display refresh rate', value: 0}] : []),
                ...[10, 20, ...framerateLimitValues].map((value) => ({id: `${value}`, name: `${value} FPS`, value})),
            ],
        ),
    ]
})

const dynamicMfgOptions: LaunchOption[] = ([
    ['xefg-dynamic-mfg', 'XeFG Dynamic MFG', 'XeFG_DynamicMFG'],
    ['xefg-dynamic-mfg-use-target-as-fps-limit', 'XeFG Dynamic MFG Use Target as FPS Limit', 'XeFG_TargetAsCapDMFG'],
    ['dlssg-dynamic-mfg', 'DLSSG Dynamic MFG', 'DLSSG_ForceDMFG'],
] as const).flatMap(([id, name, setting]) => optiScalerDropdown(
    `optiscaler-framegen-${id}`, `OptiScaler FrameGen ${name}`, `optiscaler-framegen-${id}`, setting, booleanValues,
))

// Configuration dialects are independent of recipe IDs and installer selection.
export const createOptiScalerOptions = (version: OptiScalerVersion): LaunchOption[] => [
    // Keep the legacy ID on None so re-importing clears the old OFF uninstaller.
    ...[
        {id: 'optiscaler', name: 'None', command: ''},
        {id: 'optiscaler-install', name: 'Install', command: '~/fgmod/fgmod %command%'},
        {id: 'optiscaler-uninstall', name: 'Uninstall', command: '~/fgmod/fgmod-uninstaller.sh %command%'},
    ].map((action): LaunchOption => ({
        id: action.id,
        group: '',
        name: 'OptiScaler',
        on: action.command,
        off: '',
        enableGlobally: false,
        valueId: 'optiscaler',
        valueName: action.name,
        ...(action.id === 'optiscaler' ? {fallbackValue: true} : {}),
    })),
    {
        id: 'optiscaler-nightly-upgrade',
        group: optiScalerGroup,
        name: 'OptiScaler Nightly Upgrade',
        on: updateNightly,
        off: '',
        enableGlobally: false,
        priority: -1,
    },
    {
        id: 'optiscaler-framegen',
        group: optiScalerGroup,
        name: 'OptiScaler FrameGen',
        on: optiScalerEnv('FrameGen_Enabled', 'true'),
        off: optiScalerEnv('FrameGen_Enabled', 'false'),
    },
    ...optiScalerDropdown(
        'optiscaler-menu-shortcut',
        'OptiScaler Menu Shortcut',
        'optiscaler-menu-shortcut',
        'Menu_ShortcutKey',
        menuShortcutKeyValues,
    ),
    {
        id: 'optiscaler-framegen-optifg-hudfix',
        group: optiScalerGroup,
        name: 'OptiScaler FrameGen OptiFG HUDFix',
        on: optiScalerEnv('OptiFG_HUDFix', 'true'),
        off: optiScalerEnv('OptiFG_HUDFix', 'auto'),
        enableGlobally: false,
    },
    ...optiScalerDropdown(
        'optiscaler-framegen-input',
        'OptiScaler FrameGen Input',
        'optiscaler-framegen-input',
        'FrameGen_FGInput',
        version === '10' ? frameGenInputValues
            : [...frameGenInputValues.filter(value => value.id !== 'nvngxfg' && value.id !== 'xefg'), legacyNukems],
    ),
    ...optiScalerDropdown(
        'optiscaler-framegen-output',
        'OptiScaler FrameGen Output',
        'optiscaler-framegen-output',
        'FrameGen_FGOutput',
        version === '10' ? frameGenOutputValues
            : [...frameGenOutputValues.filter(value => value.id !== 'dlssg' && value.id !== 'reprojection'), legacyNukems],
    ),
    ...optiScalerDropdown(
        'optiscaler-framerate-limit',
        'OptiScaler Framerate Limit',
        'optiscaler-framerate-limit',
        'Framerate_FramerateLimit',
        [
            {
                id: 'auto',
                name: 'Auto',
                value: 'auto',
            },
            {
                id: 'disabled',
                name: 'Disabled',
                value: '0.0',
            },
            ...framerateLimitValues.map((framerateLimit) => ({
                id: `${framerateLimit}`,
                name: `${framerateLimit}`,
                value: framerateLimit,
            })),
        ],
    ),
    ...optiScalerDropdown(
        'optiscaler-upscaler-dx11',
        'OptiScaler Upscaler (Dx11)',
        'optiscaler-upscaler-dx11',
        'Upscalers_Dx11Upscaler',
        upscalerValues(version, dx11UpscalerValues),
    ),
    ...optiScalerDropdown(
        'optiscaler-upscaler-dx12',
        'OptiScaler Upscaler (Dx12)',
        'optiscaler-upscaler-dx12',
        'Upscalers_Dx12Upscaler',
        upscalerValues(version, dx12UpscalerValues),
    ),
    ...optiScalerDropdown(
        'optiscaler-upscaler-vulkan',
        'OptiScaler Upscaler (Vulkan)',
        'optiscaler-upscaler-vulkan',
        'Upscalers_VulkanUpscaler',
        upscalerValues(version, vulkanUpscalerValues),
    ),
    ...optiScalerDropdown(
        'optiscaler-fsr4-preset',
        'OptiScaler FSR4 Preset',
        'optiscaler-fsr4-preset',
        'FSR_Fsr4Preset',
        fsr4PresetValues,
    ),
    ...(version === '10' ? optiScalerDropdown(
        'optiscaler-fsr4-gpu-support-override',
        'OptiScaler FSR4 GPU Support Override',
        'optiscaler-fsr4-gpu-support-override',
        'FSR_Fsr4GpuSupport',
        [
            {id: 'auto', name: 'Auto', value: 'auto'},
            {id: '0', name: 'No override', value: 0},
            {id: '1', name: 'FP8', value: 1},
            {id: '2', name: 'INT8', value: 2},
            {id: '3', name: 'INT8-2', value: 3},
            {id: '4', name: 'INT8 Lite', value: 4},
        ],
    ) : []),
    ...(version === '10' ? optiScalerDropdown(
        'optiscaler-fsr4-model',
        'OptiScaler FSR4 Model',
        'optiscaler-fsr4-model',
        'FSR_Fsr4Model',
        [
            {id: 'auto', name: 'Auto', value: 'auto'},
            {id: '0', name: 'FP8', value: 0},
            {id: '1', name: 'INT8', value: 1},
            {id: '2', name: 'INT8 RDNA2', value: 2},
            {id: '3', name: 'INT8 Lite', value: 3},
        ],
    ) : []),
    ...mfgOptions(version).filter(option => version === '10' || option.valueId === 'optiscaler-framegen-xefg-mfg-multiplier'),
    ...(version === '10' ? dynamicMfgOptions : []),
    ...(version === '10' ? optiScalerDropdown(
        'optiscaler-framegen-xefg-dynamic-mfg-target-rounding',
        'OptiScaler FrameGen XeFG Dynamic MFG Target Rounding',
        'optiscaler-framegen-xefg-dynamic-mfg-target-rounding',
        'XeFG_RoundingDMFG',
        [
            {id: 'auto', name: 'Auto', value: 'auto'},
            {id: '0', name: 'At most target', value: 0},
            {id: '1', name: 'Around target', value: 1},
            {id: '2', name: 'At least target', value: 2},
        ],
    ) : []),
    ...vsyncOptions(version),
]

const recipe = {
    id: 'optiscaler',
    "name": "OptiScaler",
    environments: ['linux', 'decky'],
    launchOptions: createOptiScalerOptions('0.9'),
} satisfies Recipe

export default recipe
