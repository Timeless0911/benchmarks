import node_fs from 'node:fs';import node_path from 'node:path';
export function sync(outputFiles){
const createdDirectories = new Set();
        for (const [fileName, contents] of outputFiles){
            const directory = node_path.dirname(fileName);
            if (!createdDirectories.has(directory)) {
                node_fs.mkdirSync(directory, {
                    recursive: true
                });
                createdDirectories.add(directory);
            }
            node_fs.writeFileSync(fileName, contents);
        }
}
import promises from 'node:fs/promises';import {dirname} from 'node:path';import {availableParallelism} from 'node:os';
export async function writeOutputFiles(files) {
    const entries = files.entries();
    const directories = new Map();
    const concurrency = Math.min(files.size, availableParallelism(), 4);
    let stopped = false;
    const workers = Array.from({
        length: concurrency
    }, async ()=>{
        for (const [file, contents] of entries){
            if (stopped) return;
            const dir = dirname(file);
            let ready = directories.get(dir);
            if (!ready) {
                ready = promises.mkdir(dir, {
                    recursive: true
                });
                directories.set(dir, ready);
            }
            await ready;
            await promises.writeFile(file, contents);
        }
    });
    try {
        await Promise.all(workers);
    } catch (error) {
        stopped = true;
        await Promise.allSettled(workers);
        throw error;
    }
}

export async function serialAsync(files) {
    const entries = files.entries();
    const directories = new Map();
    const concurrency = Math.min(files.size, availableParallelism(), 1);
    let stopped = false;
    const workers = Array.from({
        length: concurrency
    }, async ()=>{
        for (const [file, contents] of entries){
            if (stopped) return;
            const dir = dirname(file);
            let ready = directories.get(dir);
            if (!ready) {
                ready = promises.mkdir(dir, {
                    recursive: true
                });
                directories.set(dir, ready);
            }
            await ready;
            await promises.writeFile(file, contents);
        }
    });
    try {
        await Promise.all(workers);
    } catch (error) {
        stopped = true;
        await Promise.allSettled(workers);
        throw error;
    }
}
