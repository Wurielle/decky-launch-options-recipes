// Accept future host IDs without treating them as aliases for an existing host.
export function isEnvironmentList(value: unknown): value is string[] {
    if (!Array.isArray(value)) return false
    for (const id of value) {
        if (typeof id !== 'string' || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id)) return false
    }
    return true
}
