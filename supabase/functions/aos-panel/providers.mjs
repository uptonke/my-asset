import { endpointFor, usage } from '../aos-gemini-lite/gateway.mjs';
import { boundedText, strictJSON } from '../aos-gemini-planner-v110b/planner.mjs';

export const seats = [
  { role:'CIO', provider:'google', model:'gemini-helium', input:8192 },
  { role:'CRO', provider:'openai', model:'gpt-6-luna', input:12288 },
  { role:'AUDITOR', provider:'anthropic', model:'claude-haiku-5-5', input:12288 },
];

function wire({provider,model,effort,output}, key, system, input, schema) {
  if (provider === 'google') return [endpointFor(model), {'x-goog-api-key':key}, {
    systemInstruction:{ parts:[{ text:system }] }, contents:[{ role:'user', parts:[{ text:input }] }],
    generationConfig:{ candidateCount:1,maxOutputTokens:output,thinkingConfig:{includeThoughts:false,thinkingLevel:effort.toUpperCase()},
      responseMimeType:'application/json',responseJsonSchema:schema },
  }];
  if (provider === 'openai') return ['https://api.openai.com/v1/responses', {Authorization:'Bearer ' + key}, {
    model, instructions:system, input, store:false, max_output_tokens:output, reasoning:{ effort },
    text:{ format:{ type:'json_schema',name:'debate_turn',strict:true,schema } },
  }];
  return ['https://api.anthropic.com/v1/messages', {'x-api-key':key,'anthropic-version':'2023-06-01'}, {
    model, system, messages:[{role:'user',content:input}], max_tokens:output,
    thinking:{type:effort === 'off' ? 'disabled' : 'adaptive'},
    output_config:{...(effort === 'off' ? {} : {effort}),format:{type:'json_schema',schema}},
  }];
}

export class ProviderResponseError extends Error {}

function googleAnswer(data,model,limit,inputLimit) {
  if (data?.promptFeedback?.blockReason) throw new ProviderResponseError('BLOCKED');
  if (data?.modelVersion !== model) throw new ProviderResponseError('MODEL');
  if (!Array.isArray(data.candidates) || data.candidates.length !== 1)
    throw new ProviderResponseError('CANDIDATES');
  const {finishReason,content} = data.candidates[0] ?? {};
  if (finishReason === 'MAX_TOKENS') throw new ProviderResponseError('MAX_TOKENS');
  if (finishReason !== 'STOP') throw new ProviderResponseError('FINISH');
  if (content?.role !== 'model' || !Array.isArray(content.parts)) throw new ProviderResponseError('PARTS');
  let answer;
  for (const part of content.parts) {
    if (!part || Object.keys(part).some(k=>!['text','thought','thoughtSignature'].includes(k)) ||
        (part.thought !== undefined && typeof part.thought !== 'boolean') ||
        (part.thoughtSignature !== undefined && typeof part.thoughtSignature !== 'string'))
      throw new ProviderResponseError('PARTS');
    if (part.thoughtSignature && (part.text === undefined || part.text === '')) continue;
    if (typeof part.text !== 'string') throw new ProviderResponseError('PARTS');
    if (part.thought) continue;
    if (answer !== undefined) throw new ProviderResponseError('PARTS');
    answer = part.text;
  }
  if (!answer?.trim()) throw new ProviderResponseError('PARTS');
  let counts;
  try {
    counts = usage(data.usageMetadata,limit);
  } catch {
    throw new ProviderResponseError('USAGE');
  }
  if (!counts.input_tokens || !counts.output_tokens || !counts.total_tokens) throw new ProviderResponseError('USAGE');
  if (counts.input_tokens > inputLimit) throw new ProviderResponseError('INPUT_LIMIT');
  const output = counts.total_tokens - counts.input_tokens;
  if (output > limit) throw new ProviderResponseError('OUTPUT_LIMIT');
  return [answer,counts.input_tokens,output];
}

async function openaiEnvelope(response) {
  const maxBytes = 128 * 1024;
  if (!response.body) throw new ProviderResponseError('BODY_READ');
  let text;
  try {
    text = await boundedText(response,maxBytes);
  } catch (error) {
    if (error?.message === 'CONTRACT') throw new ProviderResponseError('BODY_LIMIT');
    if (error?.message === 'BODY_DEADLINE' || error?.name === 'TimeoutError')
      throw new ProviderResponseError('BODY_TIMEOUT');
    throw new ProviderResponseError('BODY_READ');
  }
  try {
    return strictJSON(text,maxBytes);
  } catch {
    throw new ProviderResponseError('BODY_JSON');
  }
}

async function read(response, {provider,model,effort,output:limit,input:inputLimit}) {
  if (response.status !== 200) throw Error();
  if (provider === 'google') {
    const data = strictJSON(await boundedText(response));
    return googleAnswer(data,model,limit,inputLimit);
  }
  const maxBytes = provider === 'anthropic' && effort !== 'off' ? 65536 : 32768;
  const data = provider === 'openai' ? await openaiEnvelope(response) : strictJSON(await boundedText(response,maxBytes),maxBytes);
  if (data?.model !== model) throw new ProviderResponseError('MODEL');
  if (provider === 'anthropic') {
    if (data.stop_reason === 'max_tokens') throw new ProviderResponseError('MAX_TOKENS');
    if (data.stop_reason === 'refusal') throw new ProviderResponseError('REFUSAL');
    if (data.stop_reason !== 'end_turn') throw new ProviderResponseError('FINISH');
  }
  const { input_tokens:input, output_tokens:output } = data.usage ?? {};
  if (provider === 'openai') {
    if (data.status === 'incomplete') {
      if (data.incomplete_details?.reason === 'max_output_tokens') throw new ProviderResponseError('MAX_TOKENS');
      if (data.incomplete_details?.reason === 'content_filter') throw new ProviderResponseError('BLOCKED');
    }
    if (data.status !== 'completed' || data.error) throw new ProviderResponseError('FINISH');
    const items = data.output;
    if (!Array.isArray(items) || !items.length || (items.length > 1 &&
        (effort === 'none' || items.slice(0,-1).some(item=>item?.type !== 'reasoning'))))
      throw new ProviderResponseError('PARTS');
    const message = items.at(-1);
    if (Array.isArray(message?.content) && message.content.some(part=>part?.type === 'refusal'))
      throw new ProviderResponseError('REFUSAL');
    if (message?.type !== 'message' || message.role !== 'assistant' || message.status !== 'completed' ||
        !Array.isArray(message.content) || message.content.length !== 1 || message.content[0]?.type !== 'output_text' ||
        typeof message.content[0].text !== 'string') throw new ProviderResponseError('PARTS');
    if (data.usage?.total_tokens !== input + output) throw new ProviderResponseError('USAGE');
    return [message.content[0].text,input,output];
  }
  if (data.role !== 'assistant' || !Array.isArray(data.content) ||
      data.content.at(-1)?.type !== 'text' || typeof data.content.at(-1).text !== 'string' ||
      (data.content.length > 1 && (effort === 'off' ||
        data.content.slice(0,-1).some(item=>!['thinking','redacted_thinking'].includes(item?.type)))))
    throw new ProviderResponseError('PARTS');
  if ((data.usage?.cache_creation_input_tokens ?? 0) !== 0 || (data.usage?.cache_read_input_tokens ?? 0) !== 0)
    throw new ProviderResponseError('CACHE');
  return [data.content.at(-1).text,input,output];
}

export function prepareCall(seat, key, system, context, schema) {
  const [url,headers,payload] = wire(seat,key,system,context,schema);
  const body = JSON.stringify(payload);
  if (new TextEncoder().encode(body).length > seat.input) throw Error();
  return async (fetcher,signal) => {
    const response = await fetcher(url,{method:'POST',redirect:'error',signal,body,
      headers:{'Content-Type':'application/json',...headers}});
    const [text,input,output] = await read(response,seat);
    if (!Number.isSafeInteger(input) || input < 1 || !Number.isSafeInteger(output) || output < 1)
      throw new ProviderResponseError('USAGE');
    if (input > seat.input) throw new ProviderResponseError('INPUT_LIMIT');
    if (output > seat.output) throw new ProviderResponseError('OUTPUT_LIMIT');
    return {text,input,output};
  };
}
