import boto3
from troposphere import Template, Ref, Output
from troposphere.s3 import (
    Bucket, PublicAccessBlockConfiguration,
    BucketEncryption, ServerSideEncryptionRule, ServerSideEncryptionByDefault,
    VersioningConfiguration
)

def get_account_and_kms():
    sts = boto3.client("sts")
    account_id = sts.get_caller_identity()["Account"]

    kms = boto3.client("kms")
    kms_arn = kms.describe_key(KeyId="alias/polystudent-kms1")["KeyMetadata"]["Arn"]
    return account_id, kms_arn

def build_s3_template(bucket_name, kms_arn):
    t = Template()
    t.set_version("2010-09-09")
    t.set_description("TP4 Q2 - Secure S3 bucket with KMS encryption, Private ACL and Versioning")

    s3_bucket = t.add_resource(Bucket(
        "S3Bucket",
        DeletionPolicy="Retain",
        BucketName=bucket_name,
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
        VersioningConfiguration=VersioningConfiguration(Status="Enabled")
    ))

    t.add_output(Output("S3Bucket", Description="Bucket Created!", Value=Ref(s3_bucket)))
    return t.to_json()

if __name__ == "__main__":
    account_id, kms_arn = get_account_and_kms()
    bucket_name = f"polystudents3-{account_id}"
    print(f"Clé KMS détectée : {kms_arn}")
    print(f"Nom du bucket S3 : {bucket_name}")

    json_body = build_s3_template(bucket_name, kms_arn)
    with open("s3_generated.json", "w") as f:
        f.write(json_body)
    print("Fichier s3_generated.json généré avec succès.")

    cf = boto3.client("cloudformation")
    print("Déploiement de la stack tp4-q2-s3 sur AWS ...")
    cf.create_stack(StackName="tp4-q2-s3", TemplateBody=json_body)
    cf.get_waiter("stack_create_complete").wait(StackName="tp4-q2-s3")
    print("Stack tp4-q2-s3 déployée avec succès (CREATE_COMPLETE) !")
