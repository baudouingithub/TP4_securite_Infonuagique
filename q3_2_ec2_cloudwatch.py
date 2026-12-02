import boto3
from troposphere import Template, Ref, Output
from troposphere.ec2 import Instance, BlockDeviceMapping, EbsBlockDevice
from troposphere.cloudwatch import Alarm, MetricDimension

def get_network_and_ami_params():
    cf = boto3.client("cloudformation")
    outputs = cf.describe_stacks(StackName="tp4-q1-vpc")["Stacks"][0]["Outputs"]
    out_map = {o["OutputKey"]: o["OutputValue"] for o in outputs}

    ssm = boto3.client("ssm")
    ami_id = ssm.get_parameter(
        Name="/aws/service/canonical/ubuntu/server/22.04/stable/current/amd64/hvm/ebs-gp2/ami-id"
    )["Parameter"]["Value"]

    ec2 = boto3.client("ec2")
    subnets = ec2.describe_subnets(
        SubnetIds=[out_map["PublicSubnet1"], out_map["PublicSubnet2"]]
    )["Subnets"]
    az_map = {s["SubnetId"]: s["AvailabilityZone"] for s in subnets}

    return {
        "ami_id": ami_id,
        "sg_id": out_map["SecurityGroupId"],
        "pub1": out_map["PublicSubnet1"],
        "pub2": out_map["PublicSubnet2"],
        "priv1": out_map["PrivateSubnet1"],
        "priv2": out_map["PrivateSubnet2"],
        "az1": az_map[out_map["PublicSubnet1"]],
        "az2": az_map[out_map["PublicSubnet2"]],
    }

def build_ec2_and_alarms_template(params):
    t = Template()
    t.set_version("2010-09-09")
    t.set_description("TP4 Q3.2 - 4 EC2 instances (2 Public, 2 Private) with LabRole and CloudWatch 1000 pkts/sec alarms")

    instances_spec = [
        ("PublicEC2AZ1", params["pub1"], params["az1"]),
        ("PublicEC2AZ2", params["pub2"], params["az2"]),
        ("PrivateEC2AZ1", params["priv1"], params["az1"]),
        ("PrivateEC2AZ2", params["priv2"], params["az2"]),
    ]

    # Seuil de 1000 paquets/seconde sur une période de 60 secondes = 60 000 paquets
    threshold_packets_per_minute = 60000.0

    for name, subnet_id, az in instances_spec:
        instance = t.add_resource(Instance(
            name,
            KeyName="polystudent-keypair",
            InstanceType="t3.micro",
            ImageId=params["ami_id"],
            AvailabilityZone=az,
            SecurityGroupIds=[params["sg_id"]],
            SubnetId=subnet_id,
            IamInstanceProfile="LabRole",
            BlockDeviceMappings=[
                BlockDeviceMapping(
                    DeviceName="/dev/sda1",
                    Ebs=EbsBlockDevice(DeleteOnTermination=True, VolumeSize=20)
                )
            ],
            Tags=[{"Key": "Name", "Value": f"tp4-{name}"}]
        ))
        t.add_output(Output(f"{name}Id", Value=Ref(instance)))

        for metric in ["NetworkPacketsIn", "NetworkPacketsOut"]:
            t.add_resource(Alarm(
                f"{name}{metric}Alarm",
                AlarmDescription=f"Alert when {metric} exceeds 1000 packets/sec (60000/min) on {name}",
                Namespace="AWS/EC2",
                MetricName=metric,
                Dimensions=[MetricDimension(Name="InstanceId", Value=Ref(instance))],
                Statistic="Sum",
                Period=60,
                EvaluationPeriods=1,
                Threshold=threshold_packets_per_minute,
                ComparisonOperator="GreaterThanThreshold"
            ))

    return t.to_json()

if __name__ == "__main__":
    params = get_network_and_ami_params()
    print(f"Paramètres récupérés : AMI={params['ami_id']}, SG={params['sg_id']}, AZ1={params['az1']}, AZ2={params['az2']}")

    template_body = build_ec2_and_alarms_template(params)
    with open("ec2_cloudwatch_generated.json", "w") as f:
        f.write(template_body)
    print("Fichier ec2_cloudwatch_generated.json généré avec succès.")

    cf = boto3.client("cloudformation")
    print("Déploiement de la stack tp4-q3-2-ec2 (4 instances EC2 + 8 alarmes CloudWatch)...")
    cf.create_stack(
        StackName="tp4-q3-2-ec2",
        TemplateBody=template_body,
        Capabilities=["CAPABILITY_IAM"]
    )
    cf.get_waiter("stack_create_complete").wait(StackName="tp4-q3-2-ec2")
    print("Stack tp4-q3-2-ec2 déployée avec succès (CREATE_COMPLETE) !")
