# How a code model fills the gap between two lines

Imagine working through your first Python exercise. The function signature is ready. An assertion below it tells you the answer to expect. Your cursor is just after `return`, where the expression should go.

```python
def area(width, height):
    return ▏

assert area(3, 4) == 12
```

A continuation model reading only the first two lines misses a useful clue. It cannot see the example below the cursor. I built Splice around a question that matters to an editor user. Can the model read both sides and return just enough code to connect them?

![A suggested multiplication expression in Splice](code-completion.webp)

## Give the model both sides

Open the [setup instructions](README.md), start Splice and keep the default example. The textarea holds ordinary Python. The gold marker appears in a separate preview. It is never inserted into the source.

When you choose **Suggest code**, the editor splits the source using the browser's selection boundaries. The text before the selection becomes the prefix. Everything after it becomes the suffix. With an empty selection these boundaries meet at the cursor. With a selection, the highlighted old text drops out of the request, so the model has a gap to fill.

You can reproduce the request against a local instance with this command.

```sh
curl -s http://127.0.0.1:3000/complete \
  -H 'Content-Type: application/json' \
  -d '{"prefix":"def area(width, height):\n    return ","suffix":"\n\nassert area(3, 4) == 12","limit":16}'
```

In my local CPU test the response included `"text":"width * height"`. You can check that by hand. With width 3 and height 4 the product is 12, matching the assertion. The service also returns elapsed milliseconds. The result is a proposal for review, and no part of the application evaluates it.

## Turn an insertion into a prediction

Splice uses the [base Qwen2.5-Coder model](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B) with three special tokens from its [tokenizer configuration](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B/blob/8123ea2e9354afb7ffcc6c8641d1b2f5ecf18301/tokenizer_config.json). This technique is called fill-in-the-middle. The sequence going into the model has the following shape.

```text
<|fim_prefix|>def area(width, height):
    return <|fim_suffix|>

assert area(3, 4) == 12<|fim_middle|>
```

The model can now generate the missing expression at the end of its input. In [engine.py](engine.py) the tokenizer converts each half to token IDs. The code reserves half the context budget for each side, then lets the longer side use any space left over. With 15 tokens before the cursor, for example, the suffix can occupy 753 of the 768 available slots.

The model sees the prefix tail and the suffix head. This keeps a nearby function signature and the next assertion in view even if the source file is long. A distant import can disappear. If the answer refers to the wrong helper, try moving its declaration closer to the gap.

After generation, Splice removes the prompt tokens and a terminating control token. It preserves indentation and trailing newlines. Stripping all whitespace would silently change Python code.

## Protect the edit while the model works

Try **Suggest code** and type another character before the result arrives. The editor discards the outstanding proposal. A response for a different cursor position cannot be inserted into the current selection. This matters even on a fast CPU when a user continues typing.

Try selecting an expression in an existing function. Splice shows the proposed replacement in gold. Accepting it uses the textarea's `setRangeText` method. **Undo insert** restores the previous source and selection until the next manual edit. The preview renders the suggestion as plain text, including any HTML characters.

## Put a model in one workspace

The [Codesphere pipeline](https://docs.codesphere.com/workspace-toolkit/deployment/configuring-ci-pipeline) separates setup from serving. Put this template at the workspace root, select a Python runtime and run **Prepare**. The script downloads a pinned model revision, checks every file and keeps the weights in `model/`. The virtual environment and the model live under the persistent application directory. A real completion runs before the pipeline can advance.

**Run** starts one CPU model and a small HTTP service on port 3000. The editor and the API share an origin. Once the model is loaded, a completion needs no network call to an inference provider. Source code still travels from the browser to the workspace, so restrict access and keep secrets out.

On the Mac used for testing, one smoke run peaked near 2.22 GiB of resident memory. Plan for additional space for the operating environment, context and package installation. Check memory again on the intended workspace. These measurements describe a local run.

A useful final exercise is to switch to the JavaScript example, where the semicolon already sits after the cursor. In the local test the model returned `n * 2`. Look carefully at the join with the existing semicolon before accepting it. That small check illustrates the point of a separate preview. The model proposes a fragment, and you decide whether it belongs in the surrounding program.
