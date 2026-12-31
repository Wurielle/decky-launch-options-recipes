import {QueryClient, useQuery} from '@tanstack/react-query'

import type {Recipe} from '../recipes/shared/types'
import {isEnvironmentList} from '../recipes/shared/environments'

export const queryClient = new QueryClient()

export const useGetRecipesQuery = (url: string) => {
    return useQuery<Recipe[]>({
        queryKey: ['recipes', url],
        queryFn: async () => {
            try {
                const response = await fetch(url);
                const data = await response.json();
                if (Array.isArray(data)) {
                    return data.filter(recipe =>
                        recipe && typeof recipe.name === 'string' && Array.isArray(recipe.launchOptions)
                        && (!('environments' in recipe)
                            || (isEnvironmentList(recipe.environments) && recipe.environments.includes('decky')))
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
