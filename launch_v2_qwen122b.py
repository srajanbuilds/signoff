from adaption import Adaption

dataset_id = input("Paste the uploaded verilog_train_v2_clean Dataset ID: ").strip()
if not dataset_id:
    raise SystemExit("No Dataset ID provided.")

client = Adaption()
run = client.autoscientist.create(
    dataset_id=dataset_id,
    model="Qwen/Qwen3.5-122B-A10B",
    training_method="instruction",
    augmentation_domain_rows=0,
    augmentation_general_rows=0,
    hyperparams={
        "n_epochs": 2,
        "learning_rate": 0.0001,
        "lora_r": 32,
        "lora_alpha": 64,
        "lora_dropout": 0,
        "lora_trainable_modules": "q_proj,k_proj,v_proj,o_proj",
        "min_lr_ratio": 0.1,
        "scheduler_num_cycles": 0.5,
        "warmup_ratio": 0.1,
        "max_grad_norm": 1,
        "weight_decay": 0,
        "train_on_inputs": False,
    },
)
print(f"Launched Qwen3.5-122B-A10B (v2) | Run ID: {run.id} | Status: {run.status}")