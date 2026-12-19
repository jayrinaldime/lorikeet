## Setup

run this code to install libraries 
``` cmd
!pip install litellm aio-straico instructor
```


```python
#!pip install litellm aio-straico instructor
```


```python
import litellm
from litellm import CustomLLM, completion, get_llm_provider, ModelResponse
from litellm import Router
from aio_straico import straico_client
import pprint
from json import dumps, loads
import instructor
from pydantic import BaseModel
```


```python
MODEL="straico/openai/gpt-4o-mini"
```


```python
class StraicoLLM(CustomLLM):
    def completion(self, *args, **kwargs) -> ModelResponse:
        model = kwargs["model"]
        messages = kwargs["messages"]
        is_tool_calling = False
        if len(kwargs["optional_params"])>0:
            is_tool_calling = True
            tool_params = kwargs["optional_params"]
            tool_choice = tool_params["tool_choice"]
            tools = tool_params["tools"]
            if tool_choice is not None:
                a = [{"role":"system",
                     "content": """
Use the supplied tools to assist the user. 
Please respond in PLAIN/RAW JSON format when using a tool. 
State the function name and function arguments.
Also indicate that response is a tool call by adding `use_tool` set to 1
example: 
{"use_tool":1,"name":"func_name","arguments":{"param1":"value1","param2":"value2"}}

"""},{
                     "role":"tool_choice",
                     "content": tool_choice
                 },{
                     "role":"tools",
                     "content": tools
                }
                 ]
                messages = a+messages
                
        api_key = kwargs["litellm_params"]["api_key"]     
        with straico_client(API_KEY=api_key) as client:
            msg = dumps(messages)
            response = client.prompt_completion(model, msg)
            if is_tool_calling: 
                r = response['completion']['choices'][0]["message"]["content"]
                
                if type(r) == str: 
                    r = loads(r)
                    if r["use_tool"] == 1:
                        response['completion']['choices'][0]["message"]["content"] = ""
                        tool_calls= [
                                        {
                                            "id": "tool_call_1", 
                                            "type": "function", 
                                            "function": {
                                                "name": r["name"], 
                                                "arguments": r["arguments"]
                                            }
                                        }
                                    ]
                        response['completion']['choices'][0]["message"]["tool_calls"] = tool_calls
            
            return litellm.ModelResponse(**(response['completion']), stream=False)

litellm.custom_provider_map = [ # 👈 KEY STEP - REGISTER HANDLER
        {"provider": "straico", "custom_handler": StraicoLLM()}
    ]


```


```python
resp = completion(
        model=MODEL,
        messages=[{"role": "user", "content": "Hello world!"}],
    )
resp
```




    ModelResponse(id='chatcmpl-9w6comvK5TFlN1zJEBXKYLgvlXeO6', choices=[Choices(finish_reason='stop', index=0, message=Message(content='Hello! How can I assist you today?', role='assistant', tool_calls=None, function_call=None, refusal=None))], created=1723635518, model='gpt-4o-mini-2024-07-18', object='chat.completion', system_fingerprint='fp_48196bc67a', usage=Usage(completion_tokens=9, prompt_tokens=22, total_tokens=31))




```python
response = completion(
    model = MODEL, 
    messages = [{ "content": "Hello, how are you?","role": "user"}]
)
response
```




    ModelResponse(id='chatcmpl-9w6cpl4nHG2XJMrAQ27Q7oCKtfPD1', choices=[Choices(finish_reason='stop', index=0, message=Message(content="Hello! I'm doing well, thank you. How about you?", role='assistant', tool_calls=None, function_call=None, refusal=None))], created=1723635519, model='gpt-4o-mini-2024-07-18', object='chat.completion', system_fingerprint='fp_48196bc67a', usage=Usage(completion_tokens=13, prompt_tokens=25, total_tokens=38))




```python
litellm.set_verbose = False # 👈 print DEBUG LOGS

client = instructor.patch(
    Router(
        model_list=[
            {
                "model_name": MODEL,  #openai model name
                "litellm_params": {  # params for litellm completion/embedding call - e.g.: https://github.com/BerriAI/litellm/blob/62a591f90c99120e1a51a8445f5c3752586868ea/litellm/router.py#L111
                    "model": MODEL,
                },
            }
        ]
    )
)

class UserDetail(BaseModel):
    name: str
    age: int


user = client.chat.completions.create(
    model=MODEL,
    response_model=UserDetail,
    messages=[
        {"role": "user", "content": "Extract Jason is 25 years old"},
    ],
)

assert isinstance(user, UserDetail)
assert user.name == "Jason"
assert user.age == 25

print(f"user: {user}")
```

    user: name='Jason' age=25



```python

```
