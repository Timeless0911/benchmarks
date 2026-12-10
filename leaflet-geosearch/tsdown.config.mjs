import { formats, dts, minify, trace } from './bench-common.mjs';
trace('config-eval');
export default {
 entry:{geosearch:'./src/index.ts'},format:formats,platform:'browser',target:'es2016',
 tsconfig:(process.env.TSCONFIG || './tsconfig.types.json'),outDir:'out',dts: process.env.EAGER && dts ? {eager:true} : dts, minify,sourcemap:true,clean:false,
 deps:{neverBundle:['leaflet'],alwaysBundle:['@googlemaps/js-api-loader']},
 globalName:'GeoSearch',outputOptions:(o,format)=>({...o,dir:'out/'+format,globals:{leaflet:'L'},exports:'named'}),
 report:false,
 plugins:process.env.TRACE?[{name:'timing',buildStart(){trace('buildStart')},buildEnd(){trace('buildEnd')},renderStart(){trace('renderStart')},writeBundle(){trace('writeBundle')}}]:[],
};
