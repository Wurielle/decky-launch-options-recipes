import {QueryClient, useQuery} from '@tanstack/react-query'

import type {Recipe} from '../recipes/shared/types'
import {isEnvironmentList} from '../recipes/shared/environments'
import {detectDeckyOS} from './decky-os'

export const queryClient = new QueryClient()

export const useGetRecipesQuery = (url: string) => {
    return useQuery<Recipe[]>({
        queryKey: ['recipes', url],
        queryFn: async () => {
            try {
                const [response, os] = await Promise.all([fetch(url), detectDeckyOS()])
                const data = await response.json();
                if (Array.isArray(data)) {
                    return data.filter(recipe =>
                        recipe && typeof recipe.name === 'string' && Array.isArray(recipe.launchOptions)
                        && (!('environments' in recipe)
                            || (os !== undefined && isEnvironmentList(recipe.environments)
                                && recipe.environments.includes('decky') && recipe.environments.includes(os)))
                    )
                }
            } catch (e) {
                const message = e instanceof Error ? e.message : ''
                console.error('Error fetching recipes', message)
            }
            return [];
        },
    });
}
