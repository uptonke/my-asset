import {createPlannerGateway} from "./planner.mjs";
Deno.serve(createPlannerGateway((name: string)=>Deno.env.get(name)));
