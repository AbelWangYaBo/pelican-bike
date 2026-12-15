// Where the files in public/ live, relative to the page.
//
// The site is not always at the root of a domain: GitHub Pages serves a project at
// https://<user>.github.io/<repository>/. Vite's BASE_URL carries the configured base ("./" in
// the build), so these addresses resolve against wherever the page itself was loaded from.

const base = import.meta.env.BASE_URL;

/** @param {string} path relative to public/, e.g. "models/pelican-bike.glb" */
export const asset = (path) => `${base}${path}`;
