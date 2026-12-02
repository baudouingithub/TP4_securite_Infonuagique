import boto3
from troposphere import Template, Ref, Output, GetAtt
from troposphere.s3 import (
    Bucket, PublicAccessBlockConfiguration,
    BucketEncryption, ServerSideEncryptionRule, ServerSideEncryptionByDefault,
    VersioningConfiguration, ReplicationConfiguration,
    ReplicationConfigurationRules, ReplicationConfigurationRulesDestination
)

def get_account_kms_role():
    sts = boto3.client("sts")
    account_id = sts.get_caller_identity()["Account"]

    kms = boto3.client("kms")
    kms_arn = kms.describe_key(KeyId="alias/polystudent-kms1")["KeyMetadata"]["Arn"]

    iam = boto3.client("iam")
    role_arn = iam.get_role(RoleName="LabRole")["Role"]["Arn"]

    return account_id, kms_arn, role_arn

def build_s3_replication_template(account_id, kms_arn, role_arn):
    t = Template()
    t.set_version("2010-09-09")
    t.set_description("TP4 Q3.3a - S3 Bucket with KMS, Versioning and S3 Replication")

    main_bucket_name = f"polystudents3-{account_id}"
    replica_bucket_name = f"polystudents3-back-{account_id}"

    # 1. Compartiment de destination 
    replica_bucket = t.add_resource(Bucket(
        "ReplicaS3Bucket",
        DeletionPolicy="Retain",
        BucketName=replica_bucket_name,
        AccessControl="Private",
        PublicAccessBlockConfiguration=PublicAccessBlockConfiguration(
            BlockPublicAcls=True,
            BlockPublicPolicy=True,
            IgnorePublicAcls=True,
            RestrictPublicBuckets=True
        ),
        BucketEncryption=BucketEncryption(
            ServerSideEncryptionConfiguration=[
                ServerSideEncryptionRule(
                    ServerSideEncryptionByDefault=ServerSideEncryptionByDefault(
                        SSEAlgorithm="AES256"
                    )
                )
            ]
        ),
        VersioningConfiguration=VersioningConfiguration(Status="Enabled")
    ))

    # 2. Compartiment principal avec règle de réplication vers polystudents3-back
    s3_bucket = t.add_resource(Bucket(
        "S3Bucket",
        DeletionPolicy="Retain",
        DependsOn="ReplicaS3Bucket",
        BucketName=main_bucket_name,
        AccessControl="Private",
        PublicAccessBlockConfiguration=PublicAccessBlockConfiguration(
            BlockPublicAcls=True,
            BlockPublicPolicy=True,
            IgnorePublicAcls=True,
            RestrictPublicBuckets=True
        ),
        BucketEncryption=BucketEncryption(
            ServerSideEncryptionConfiguration=[
                ServerSideEncryptionRule(
                    ServerSideEncryptionByDefault=ServerSideEncryptionByDefault(
                        SSEAlgorithm="aws:kms",
                        KMSMasterKeyID=kms_arn
                    )
                )
            ]
        ),
        VersioningConfiguration=VersioningConfiguration(Status="Enabled"),
        ReplicationConfiguration=ReplicationConfiguration(
            Role=role_arn,
            Rules=[
                ReplicationConfigurationRules(
                    Id="ReplicateAllToReplicaBucket",
                    Prefix="",
                    Status="Enabled",
                    Destination=ReplicationConfigurationRulesDestination(
                        Bucket=GetAtt(replica_bucket, "Arn")
                    )
                )
            ]
        )
    ))

    t.add_output([
        Output("S3Bucket", Description="Main S3 Bucket", Value=Ref(s3_bucket)),
        Output("ReplicaS3Bucket", Description="Backup S3 Bucket", Value=Ref(replica_bucket))
    ])
    return t.to_json()

if __name__ == "__main__":
    account_id, kms_arn, role_arn = get_account_kms_role()
    print(f"Compte : {account_id} | Role : {role_arn}")

    template_body = build_s3_replication_template(account_id, kms_arn, role_arn)
    with open("s3_replication_generated.json", "w") as f:
        f.write(template_body)
    print("Fichier s3_replication_generated.json généré avec succès.")

    cf = boto3.client("cloudformation")
    print("Mise à jour de la stack tp4-q2-s3 avec la réplication S3 ...")
    cf.update_stack(StackName="tp4-q2-s3", TemplateBody=template_body)
    cf.get_waiter("stack_update_complete").wait(StackName="tp4-q2-s3")
    print("Stack tp4-q2-s3 mise à jour avec succès (UPDATE_COMPLETE) !")
