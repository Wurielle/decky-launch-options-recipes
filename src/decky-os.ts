export type DeckyOS = 'windows' | 'linux'

// EOSType in @decky/ui, from Windows through Win11 and Linux through Linux510.
function fromSteamType(value: unknown): DeckyOS | undefined {
    if (typeof value !== 'number' || !Number.isInteger(value)) return undefined
    if (value >= 0 && value <= 20) return 'windows'
    if (value >= -203 && value <= -182) return 'linux'
    return undefined
}

function browserOS(): DeckyOS | undefined {
    try {
        const browser = navigator as Navigator & {userAgentData?: {platform?: string}}
        const platform = browser.userAgentData?.platform || browser.platform
        if (/^(windows|win32|win64)$/i.test(platform)) return 'windows'
        if (/^linux(?:\s|$)/i.test(platform)) return 'linux'
    } catch {
        // A restricted CEF context can deny navigator access.
    }
    return undefined
}

export async function detectDeckyOS(): Promise<DeckyOS | undefined> {
    let timer: ReturnType<typeof setTimeout> | undefined
    try {
        const system = typeof SteamClient === 'undefined' ? undefined : SteamClient?.System
        if (typeof system?.GetOSType !== 'function') return browserOS()
        // An explicit unsupported OS is authoritative. Only fall back when
        // the Steam bridge itself is unavailable, rejects or stops responding.
        return await Promise.race([
            Promise.resolve(system.GetOSType()).then(fromSteamType),
            new Promise<DeckyOS | undefined>(resolve => {
                timer = setTimeout(() => resolve(browserOS()), 500)
            }),
        ])
    } catch {
        return browserOS()
    } finally {
        if (timer !== undefined) clearTimeout(timer)
    }
}
