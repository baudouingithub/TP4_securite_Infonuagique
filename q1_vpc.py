import boto3
from troposphere import Template, Parameter, Ref, Sub, Select, GetAZs, Join, GetAtt, Output, Tags
from troposphere.ec2 import (
    VPC, Subnet, InternetGateway, VPCGatewayAttachment,
    EIP, NatGateway, RouteTable, Route, SubnetRouteTableAssociation,
    SecurityGroup, SecurityGroupRule
)

def build_vpc_template():
    t = Template()
    t.set_version("2010-09-09")
    t.set_description("TP4 Q1 - VPC architecture with 2 AZs, Public/Private subnets, IGW, 2 NAT Gateways and SG")

    # Paramètres (Fig. 1 & 2)
    env_name = t.add_parameter(Parameter(
        "EnvironmentName",
        Description="Environment name prefixed to resource names",
        Type="String",
        Default="polystudentlab-py"
    ))
    vpc_cidr = t.add_parameter(Parameter(
        "VpcCIDR",
        Description="VPC CIDR block",
        Type="String",
        Default="10.0.0.0/16"
    ))
    pub1_cidr = t.add_parameter(Parameter(
        "PublicSubnet1CIDR",
        Description="Public subnet in AZ1",
        Type="String",
        Default="10.0.0.0/24"
    ))
    pub2_cidr = t.add_parameter(Parameter(
        "PublicSubnet2CIDR",
        Description="Public subnet in AZ2",
        Type="String",
        Default="10.0.16.0/24"
    ))
    priv1_cidr = t.add_parameter(Parameter(
        "PrivateSubnet1CIDR",
        Description="Private subnet in AZ1",
        Type="String",
        Default="10.0.128.0/24"
    ))
    priv2_cidr = t.add_parameter(Parameter(
        "PrivateSubnet2CIDR",
        Description="Private subnet in AZ2",
        Type="String",
        Default="10.0.144.0/24"
    ))

    vpc = t.add_resource(VPC(
        "VPC", CidrBlock=Ref(vpc_cidr), EnableDnsSupport=True, EnableDnsHostnames=True,
        Tags=Tags(Name=Ref(env_name))
    ))

    pub_subnet1 = t.add_resource(Subnet(
        "PublicSubnet1", VpcId=Ref(vpc), AvailabilityZone=Select(0, GetAZs("")),
        CidrBlock=Ref(pub1_cidr), MapPublicIpOnLaunch=True,
        Tags=Tags(Name=Sub("${EnvironmentName} Public Subnet (AZ1)"))
    ))
    pub_subnet2 = t.add_resource(Subnet(
        "PublicSubnet2", VpcId=Ref(vpc), AvailabilityZone=Select(1, GetAZs("")),
        CidrBlock=Ref(pub2_cidr), MapPublicIpOnLaunch=True,
        Tags=Tags(Name=Sub("${EnvironmentName} Public Subnet (AZ2)"))
    ))
    priv_subnet1 = t.add_resource(Subnet(
        "PrivateSubnet1", VpcId=Ref(vpc), AvailabilityZone=Select(0, GetAZs("")),
        CidrBlock=Ref(priv1_cidr), MapPublicIpOnLaunch=False,
        Tags=Tags(Name=Sub("${EnvironmentName} Private Subnet (AZ1)"))
    ))
    priv_subnet2 = t.add_resource(Subnet(
        "PrivateSubnet2", VpcId=Ref(vpc), AvailabilityZone=Select(1, GetAZs("")),
        CidrBlock=Ref(priv2_cidr), MapPublicIpOnLaunch=False,
        Tags=Tags(Name=Sub("${EnvironmentName} Private Subnet (AZ2)"))
    ))

    igw = t.add_resource(InternetGateway("InternetGateway", Tags=Tags(Name=Ref(env_name))))
    t.add_resource(VPCGatewayAttachment("InternetGatewayAttachment", InternetGatewayId=Ref(igw), VpcId=Ref(vpc)))

    nat1_eip = t.add_resource(EIP("NatGateway1EIP", DependsOn="InternetGatewayAttachment", Domain="vpc"))
    nat2_eip = t.add_resource(EIP("NatGateway2EIP", DependsOn="InternetGatewayAttachment", Domain="vpc"))
    nat1 = t.add_resource(NatGateway("NatGateway1", AllocationId=GetAtt(nat1_eip, "AllocationId"), SubnetId=Ref(pub_subnet1)))
    nat2 = t.add_resource(NatGateway("NatGateway2", AllocationId=GetAtt(nat2_eip, "AllocationId"), SubnetId=Ref(pub_subnet2)))

    pub_rt = t.add_resource(RouteTable("PublicRouteTable", VpcId=Ref(vpc), Tags=Tags(Name=Sub("${EnvironmentName} Public Routes"))))
    t.add_resource(Route("DefaultPublicRoute", DependsOn="InternetGatewayAttachment", RouteTableId=Ref(pub_rt), DestinationCidrBlock="0.0.0.0/0", GatewayId=Ref(igw)))
    t.add_resource(SubnetRouteTableAssociation("PublicSubnet1RouteTableAssociation", RouteTableId=Ref(pub_rt), SubnetId=Ref(pub_subnet1)))
    t.add_resource(SubnetRouteTableAssociation("PublicSubnet2RouteTableAssociation", RouteTableId=Ref(pub_rt), SubnetId=Ref(pub_subnet2)))

    priv_rt1 = t.add_resource(RouteTable("PrivateRouteTable1", VpcId=Ref(vpc), Tags=Tags(Name=Sub("${EnvironmentName} Private Routes (AZ1)"))))
    t.add_resource(Route("DefaultPrivateRoute1", RouteTableId=Ref(priv_rt1), DestinationCidrBlock="0.0.0.0/0", NatGatewayId=Ref(nat1)))
    t.add_resource(SubnetRouteTableAssociation("PrivateSubnet1RouteTableAssociation", RouteTableId=Ref(priv_rt1), SubnetId=Ref(priv_subnet1)))

    priv_rt2 = t.add_resource(RouteTable("PrivateRouteTable2", VpcId=Ref(vpc), Tags=Tags(Name=Sub("${EnvironmentName} Private Routes (AZ2)"))))
    t.add_resource(Route("DefaultPrivateRoute2", RouteTableId=Ref(priv_rt2), DestinationCidrBlock="0.0.0.0/0", NatGatewayId=Ref(nat2)))
    t.add_resource(SubnetRouteTableAssociation("PrivateSubnet2RouteTableAssociation", RouteTableId=Ref(priv_rt2), SubnetId=Ref(priv_subnet2)))

    ports = [
        ("tcp", 22, 22), ("tcp", 80, 80), ("tcp", 443, 443),
        ("tcp", 53, 53), ("udp", 53, 53), ("tcp", 1433, 1433),
        ("tcp", 5432, 5432), ("tcp", 3306, 3306), ("tcp", 3389, 3389),
        ("tcp", 1514, 1514), ("udp", 1514, 1514), ("tcp", 9200, 9300)
    ]
    sg = t.add_resource(SecurityGroup(
        "IngressSecurityGroup",
        GroupName="polystudent-sg-py",
        GroupDescription="Security group allows SSH, HTTP, HTTPS, DNS, DBs, RDP, OSSEC, Elasticsearch",
        VpcId=Ref(vpc),
        SecurityGroupIngress=[
            SecurityGroupRule(IpProtocol=proto, FromPort=p_from, ToPort=p_to, CidrIp="0.0.0.0/0")
            for proto, p_from, p_to in ports
        ]
    ))

    t.add_output([
        Output("VPC", Value=Ref(vpc)),
        Output("PublicSubnet1", Value=Ref(pub_subnet1)),
        Output("PublicSubnet2", Value=Ref(pub_subnet2)),
        Output("PrivateSubnet1", Value=Ref(priv_subnet1)),
        Output("PrivateSubnet2", Value=Ref(priv_subnet2)),
        Output("SecurityGroupId", Value=GetAtt(sg, "GroupId"))
    ])
    return t.to_yaml()

if __name__ == "__main__":
    yaml_body = build_vpc_template()
    with open("vpc_generated.yaml", "w") as f:
        f.write(yaml_body)
    print("Fichier vpc_generated.yaml généré avec succès.")
    cf = boto3.client("cloudformation")
    print("Déploiement de la stack tp4-q1-vpc sur AWS ...")
    cf.create_stack(StackName="tp4-q1-vpc", TemplateBody=yaml_body)
    cf.get_waiter("stack_create_complete").wait(StackName="tp4-q1-vpc")
    print("Stack tp4-q1-vpc déployée avec succès (CREATE_COMPLETE) !")
