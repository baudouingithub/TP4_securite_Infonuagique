import boto3
from troposphere import Template, Ref, Output, GetAtt
from troposphere.s3 import (
    Bucket, BucketPolicy, PublicAccessBlockConfiguration,
    BucketEncryption, ServerSideEncryptionRule, ServerSideEncryptionByDefault,
    VersioningConfiguration, ReplicationConfiguration,
    ReplicationConfigurationRules, ReplicationConfigurationRulesDestination
)
from troposphere.cloudtrail import Trail

def get_account_kms_role():
    sts = boto3.client("sts")
    account_id = sts.get_caller_identity()["Account"]

    kms = boto3.client("kms")
    kms_arn = kms.describe_key(KeyId="alias/polystudent-kms1")["KeyMetadata"]["Arn"]

    iam = boto3.client("iam")
    role_arn = iam.get_role(RoleName="LabRole")["Role"]["Arn"]

    return account_id, kms_arn, role_arn

def build_s3_cloudtrail_template(account_id, kms_arn, role_arn):
    t = Template()
    t.set_version("2010-09-09")
    t.set_description("TP4 Q3.3b - S3 Bucket with Replication and CloudTrail logging")

    main_bucket_name = f"polystudents3-{account_id}"
    back_bucket_name = f"polystudents3-back-{account_id}"

    back_bucket = t.add_resource(Bucket(
        "ReplicaS3Bucket",
        DeletionPolicy="Retain",
        BucketName=back_bucket_name,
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
                        Bucket=GetAtt(back_bucket, "Arn")
                    )
                )
            ]
        )
    ))

    t.add_resource(BucketPolicy(
        "S3BucketPolicy",
        Bucket=Ref(s3_bucket),
        PolicyDocument={
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "AWSCloudTrailAclCheck",
                    "Effect": "Allow",
                    "Principal": {"Service": "cloudtrail.amazonaws.com"},
                    "Action": "s3:GetBucketAcl",
                    "Resource": f"arn:aws:s3:::{main_bucket_name}",
                    "Condition": {
                        "StringEquals": {
                            "aws:SourceArn": f"arn:aws:cloudtrail:us-east-1:{account_id}:trail/polystudent-trail"
                        }
                    }
                },
                {
                    "Sid": "AWSCloudTrailWrite",
                    "Effect": "Allow",
                    "Principal": {"Service": "cloudtrail.amazonaws.com"},
                    "Action": "s3:PutObject",
                    "Resource": f"arn:aws:s3:::{main_bucket_name}/cloudtrail/AWSLogs/{account_id}/*",
                    "Condition": {
                        "StringEquals": {
                            "s3:x-amz-acl": "bucket-owner-full-control",
                            "aws:SourceArn": f"arn:aws:cloudtrail:us-east-1:{account_id}:trail/polystudent-trail"
                        }
                    }
                },
                {
                    "Sid": "AWSLogDeliveryAclCheck",
                    "Effect": "Allow",
                    "Principal": {"Service": "delivery.logs.amazonaws.com"},
                    "Action": "s3:GetBucketAcl",
                    "Resource": f"arn:aws:s3:::{main_bucket_name}"
                },
                {
                    "Sid": "AWSLogDeliveryWrite",
                    "Effect": "Allow",
                    "Principal": {"Service": "delivery.logs.amazonaws.com"},
                    "Action": "s3:PutObject",
                    "Resource": f"arn:aws:s3:::{main_bucket_name}/vpc-flow-logs/AWSLogs/{account_id}/*",
                    "Condition": {"StringEquals": {"s3:x-amz-acl": "bucket-owner-full-control"}}
                }
            ]
        }
    ))

    trail = t.add_resource(Trail(
        "PolystudentCloudTrail",
        DependsOn="S3BucketPolicy",
        TrailName="polystudent-trail",
        S3BucketName=Ref(s3_bucket),
        S3KeyPrefix="cloudtrail",
        IsLogging=True,
        IncludeGlobalServiceEvents=True,
        IsMultiRegionTrail=False,
        EnableLogFileValidation=True
    ))

    t.add_output([
        Output("S3Bucket", Description="Main S3 Bucket", Value=Ref(s3_bucket)),
        Output("ReplicaS3Bucket", Description="Backup S3 Bucket", Value=Ref(back_bucket)),
        Output("CloudTrailName", Description="CloudTrail Trail Name", Value=Ref(trail))
    ])
    return t.to_json()

if __name__ == "__main__":
    account_id, kms_arn, role_arn = get_account_kms_role()
    print(f"Compte : {account_id} | Role : {role_arn}")

    template_body = build_s3_cloudtrail_template(account_id, kms_arn, role_arn)
    with open("s3_cloudtrail_generated.json", "w") as f:
        f.write(template_body)
    print("Fichier s3_cloudtrail_generated.json généré avec succès.")

    cf = boto3.client("cloudformation")
    print("Mise à jour de la stack tp4-q2-s3 avec CloudTrail ...")
    cf.update_stack(
        StackName="tp4-q2-s3",
        TemplateBody=template_body,
        Capabilities=["CAPABILITY_IAM"]
    )
    cf.get_waiter("stack_update_complete").wait(StackName="tp4-q2-s3")
    print("Stack tp4-q2-s3 mise à jour avec succès (UPDATE_COMPLETE) !")
