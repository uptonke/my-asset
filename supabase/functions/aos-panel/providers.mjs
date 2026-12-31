import { candidate, endpointFor, usage } from '../aos-gemini-lite/gateway.mjs';
import { boundedText, strictJSON } from '../aos-gemini-planner-v110b/planner.mjs';

export const seats = [
  { role:'CIO', provider:'google', model:'gemini-helium', input:8192 },
  { role:'CRO', provider:'openai', model:'gpt-6-luna', input:12288 },
  { role:'AUDITOR', provider:'anthropic', model:'claude-haiku-5-5', input:12288 },
];

function wire({provider,model}, key, system, input, schema) {
  if (provider === 'google') return [endpointFor(model), {'x-goog-api-key':key}, {
    systemInstruction:{ parts:[{ text:system }] }, contents:[{ role:'user', parts:[{ text:input }] }],
    generationConfig:{ candidateCount:1,maxOutputTokens:512,thinkingConfig:{thinkingLevel:'LOW'},
      responseMimeType:'application/json',responseJsonSchema:schema },
  }];
  if (provider === 'openai') return ['https://api.openai.com/v1/responses', {Authorization:'Bearer ' + key}, {
    model, instructions:system, input, store:false, max_output_tokens:512, reasoning:{ effort:'none' },
    text:{ format:{ type:'json_schema',name:'debate_turn',strict:true,schema } },
  }];
  return ['https://api.anthropic.com/v1/messages', {'x-api-key':key,'anthropic-version':'2023-06-01'}, {
    model, system, messages:[{role:'user',content:input}], max_tokens:512, thinking:{type:'disabled'},
    output_config:{format:{type:'json_schema',schema}},
  }];
}

async function read(response, {provider,model}) {
  if (response.status !== 200) throw Error();
  if (provider === 'google') {
    const part = await candidate(response,model);
    const counts = usage(part.meta);
    if (!counts.output_tokens) throw Error();
    return [part.text, counts.input_tokens, counts.total_tokens - counts.input_tokens];
  }
  const data = strictJSON(await boundedText(response,32768),32768);
  if (data.model !== model) throw Error();
  const { input_tokens:input, output_tokens:output } = data.usage;
  if (provider === 'openai') {
    const message = data.output?.[0];
    if (data.status !== 'completed' || data.error || !Array.isArray(data.output) || data.output.length !== 1 ||
        message.type !== 'message' || message.role !== 'assistant' || message.status !== 'completed' ||
        !Array.isArray(message.content) || message.content.length !== 1 || message.content[0].type !== 'output_text' ||
        data.usage.total_tokens !== input + output) throw Error();
    return [message.content[0].text,input,output];
  }
  if (data.role !== 'assistant' || data.stop_reason !== 'end_turn' || !Array.isArray(data.content) ||
      data.content.length !== 1 || data.content[0].type !== 'text' ||
      (data.usage.cache_creation_input_tokens ?? 0) !== 0 || (data.usage.cache_read_input_tokens ?? 0) !== 0) throw Error();
  return [data.content[0].text,input,output];
}

export function prepareCall(seat, key, system, context, schema) {
  const [url,headers,payload] = wire(seat,key,system,context,schema);
  const body = JSON.stringify(payload);
  if (new TextEncoder().encode(body).length > seat.input) throw Error();
  return async (fetcher,signal) => {
    const response = await fetcher(url,{method:'POST',redirect:'error',signal,body,
      headers:{'Content-Type':'application/json',...headers}});
    const [text,input,output] = await read(response,seat);
    if (!Number.isSafeInteger(input) || input < 1 || input > seat.input ||
        !Number.isSafeInteger(output) || output < 1 || output > 512) throw Error();
    return {text,input,output};
  };
}
