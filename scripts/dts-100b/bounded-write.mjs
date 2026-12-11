import promises from 'node:fs/promises';
import { dirname } from 'node:path';

// The PR writer with an explicit in-flight file limit for this sweep.
export async function writeWithLimit(files, limit) {
    const entries = files.entries();
    const directories = new Map();
    const concurrency = Math.min(files.size, limit);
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
