# Decision model coverage

Checked December 15, 2026. Only measured runs have scores. A general chat model and a task-specific classifier cannot stand in for a vendor's typed decision model.

## Open checkpoints for the OGR gateway

| Publisher | Checkpoint | Typed decisions | Text spans |
|---|---|---|---|
| Perplexity | [Decider Flash v1.3](https://huggingface.co/perplexity-ai/pplx-decider-flash-v1.3/tree/d06fb3f2d97e0a52325a0d463c450cf0338f44fe) | Choice and Noul | Native Locate |
| Amazon / Strands | [Strands 2B](https://huggingface.co/StrandsAgents/strands-decider-2B-qwen3.5-v1-2610/tree/4d27d8d7edcfd6616806c8684e20e2673684e283) | Choice and Noul | Unsupported |
| Ant / inclusionAI | [LemonDecider 4B](https://huggingface.co/inclusionAI/LemonDecider/tree/4193a122beb01e1ecaf796daf288d5f4b949bae9) | Choice and Noul | Unsupported |
| vLLM Semantic Router | [D3 27B W4A16-GPTQ](D3.md) | Choice and Noul | Unsupported |

The [Amazon release](https://huggingface.co/amazon/strands-decider-2B-qwen3.5-v1-2610) has identical adapter and readout SHA-256 hashes to the tested Strands checkpoint. It counts once. Its base is [Qwen3.5-2B-Base](https://huggingface.co/Qwen/Qwen3.5-2B-Base/tree/b1485b2fa6dfa1287294f269f5fb618e03d52d7c). Other sizes and releases require separate measurements.

The [later Perplexity snapshot](https://huggingface.co/perplexity-ai/pplx-decider-flash-v1.3/tree/3df8d577c17facbdc995536bfb65785f1582a1e6) changed tokenizer.json. Its hash fails the Locate adapter's built-in base check. We pinned the preceding public revision for every task. The original tokenizer matches the adapter manifest. Verification stays enabled. The bridge maps span to locate and score to confidence, serializes structured state as compact Unicode JSON for Locate, and returns the model's verbatim text. The runner checks the text against the last message. No binary substitute is used.

## Reproduce the local models

Use a separate Python 3.12 environment with CUDA PyTorch 2.14.1, torchvision 0.29.1, transformers 5.17.0 and strands-decider 0.4.0. Download the indicated snapshots into folders with the exact model names below. Review checkpoint code before running it. The Strands loader also resolves the base from the Hugging Face cache. Start one process at a time.

```bash
python adapters/systemone.py pplx /models/pplx-decider-flash-v1.3
python adapters/systemone.py strands /models/strands-decider-2B-qwen3.5-v1-2610
python adapters/systemone.py lemon /models/LemonDecider
```

Configure the OGR vllm provider with the loopback base URL http://127.0.0.1:18105/v1. The gateway speaks System One to the bridge. The bridge does not run the vLLM inference engine. Pass the model folder name prefixed with vllm/ to the runner. The published runs use eight clients and a 60 second timeout. Latency includes queuing, network and gateway time. These measurements include shared hardware and should not be used to rank inference engines.

## Additional candidates without scores

* [Microsoft-Decision-1.1](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-microsoft-decision) has documented hosted access. No official public weights were found. A configured endpoint is required.
* [Tencent WeMM-Decision-4B](https://huggingface.co/tencent/WeMM-Decision-4B) lists Apache 2.0 with gated downloads. The evaluation account did not have weight access.
* [Ant Digital LingDT-Decision-Fast-1.0](https://huggingface.co/antdigital-ai/LingDT-Decision-Fast-1.0) advertises decision and extraction interfaces separately. An extraction endpoint needs a verified mapping to OGR span requests. The model card did not specify a license in its metadata.
* [Intern-Decision 2B](https://huggingface.co/internlm/Intern-Decision-2B) and [T-Decision 2B](https://huggingface.co/t-tech/T-Decision-1-2B) publish Apache 2.0 checkpoints for typed decisions.

## Runtime observations

The published Strands rows use CUDA. During staging, a CPU run answered 203 of the 286 pilot cases correctly. The CUDA run answered 202. The difference was one tool authorization decision. Strands returned a request for clarification on 20 of the 24 original intent cases on CUDA. Its five external errors exceeded the runtime's 4,096-token context window. We did not shorten those prompts.

The GPU was shared. The Strands external evaluation paused for another workload and resumed from the last saved prediction with the same model and parameters. Timings include only measured calls. Traffic and errors can vary independently of model quality.
