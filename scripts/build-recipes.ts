import {promises as fs} from 'node:fs';
import {execFileSync} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

import type {Recipe, Store} from '../recipes/shared/types.js';
import {isEnvironmentList} from '../recipes/shared/environments.js';
import storeMetadata from '../store.config.js';

const currentDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(currentDir, '..', '..', '..');
const recipesDir = path.join(repoRoot, 'recipes');
const compiledRecipesDir = path.join(repoRoot, '.generated', 'recipes-build', 'recipes');
const outputPath = path.join(repoRoot, 'recipes.json');
const storeOutputPath = path.join(repoRoot, 'store.json');
const environmentPlaceholderPattern = /\{\{env:([A-Z_][A-Z0-9_]*)\}\}/g;
const ignoredRecipeDirectories = new Set(['shared']);

function resolveEnvironmentPlaceholders(value: unknown, fileName: string): unknown {
  if (typeof value === 'string') {
    return value.replace(
      environmentPlaceholderPattern,
      (_placeholder: string, variableName: string) => {
        const environmentValue = process.env[variableName];

        if (environmentValue === undefined) {
          throw new Error(
            `Recipe "${fileName}" requires the environment variable "${variableName}".`,
          );
        }

        return environmentValue;
      },
    );
  }

  if (Array.isArray(value)) {
    return value.map((item) => resolveEnvironmentPlaceholders(item, fileName));
  }

  if (value !== null && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value).map(([key, nestedValue]) => [
        key,
        resolveEnvironmentPlaceholders(nestedValue, fileName),
      ]),
    );
  }

  return value;
}

async function getRecipeModulePaths(): Promise<string[]> {
  const entries = await fs.readdir(recipesDir, {withFileTypes: true});
  const modulePaths = new Map<string, string>();

  const addModulePath = (recipeId: string, modulePath: string) => {
    const existingModulePath = modulePaths.get(recipeId);

    if (existingModulePath !== undefined) {
      throw new Error(
        `Recipe "${recipeId}" is defined by both "${existingModulePath}" and "${modulePath}".`,
      );
    }

    modulePaths.set(recipeId, modulePath);
  };

  for (const entry of entries) {
    if (
      entry.isFile()
      && entry.name.endsWith('.ts')
      && entry.name !== 'index.ts'
    ) {
      const recipeId = path.basename(entry.name, '.ts');
      addModulePath(recipeId, `${recipeId}.js`);
      continue;
    }

    if (!entry.isDirectory() || ignoredRecipeDirectories.has(entry.name)) {
      continue;
    }

    try {
      await fs.access(path.join(recipesDir, entry.name, 'index.ts'));
      addModulePath(entry.name, path.join(entry.name, 'index.js'));
    } catch {
      // Directories without an index.ts are not recipe sources.
    }
  }

  return [...modulePaths.values()].sort();
}

async function getExistingRecipeOrder(): Promise<Map<string, number>> {
  try {
    const json = execFileSync('git', ['show', 'HEAD:recipes.json'], {
      cwd: repoRoot,
      encoding: 'utf8',
    });
    const recipes = JSON.parse(json) as Recipe[];

    return new Map(recipes.map((recipe, index) => [recipe.name, index]));
  } catch {
    return new Map();
  }
}

async function loadRecipes(): Promise<Recipe[]> {
  const modulePaths = await getRecipeModulePaths();

  return Promise.all(
    modulePaths.map(async (modulePath) => {
      const moduleUrl = pathToFileURL(path.join(compiledRecipesDir, modulePath)).href;
      const module = await import(moduleUrl);

      const recipe = resolveEnvironmentPlaceholders(module.default, modulePath) as Recipe;
      if ('environments' in recipe && !isEnvironmentList(recipe.environments)) {
        throw new Error(`Recipe "${modulePath}" must declare environments as an array of lowercase host IDs.`);
      }
      return recipe;
    }),
  );
}

async function main() {
  // CI supplies the source branch explicitly, including for detached PR checkouts.
  process.env.RECIPE_BRANCH ??= execFileSync('git', ['branch', '--show-current'], {
    cwd: repoRoot,
    encoding: 'utf8',
  }).trim();
  if (!process.env.RECIPE_BRANCH) {
    throw new Error('Set RECIPE_BRANCH when building from a detached checkout.');
  }
  const store = resolveEnvironmentPlaceholders(storeMetadata, 'store.config.ts') as Store;
  const recipes = await loadRecipes();
  const existingOrder = await getExistingRecipeOrder();
  recipes.sort((a, b) => {
    const aIndex = existingOrder.get(a.name) ?? Number.MAX_SAFE_INTEGER;
    const bIndex = existingOrder.get(b.name) ?? Number.MAX_SAFE_INTEGER;

    if (aIndex !== bIndex) {
      return aIndex - bIndex;
    }

    return a.name.localeCompare(b.name);
  });
  const json = `${JSON.stringify(recipes, null, 2)}\n`;
  await fs.writeFile(outputPath, json, 'utf8');
  await fs.writeFile(storeOutputPath, `${JSON.stringify(store, null, 2)}\n`, 'utf8');
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
